import json
import math
import uuid
import bpy
from bpy.types import Operator
from bpy.props import BoolProperty, EnumProperty, IntProperty, StringProperty
from mathutils import Matrix, Vector, geometry as mu_geometry
from bpy_extras import view3d_utils

from . import architectural_components, architectural_recipes, compound_geometry, connected_transforms, geometry, interaction_units, junctions, library, placement_parameters, primitives, profile_presets, profile_transforms, properties, primitive_geometry, semantic_gestures, user_profiles, viewport_overlay, viewport_semantics
from . import EXTENSION_VERSION, construction_snap, draw_geometry, semantic_paths, tangent_repeat, component_assembly


def _settings(context):
    return context.scene.cpc_settings


def _builder_parts(
    scene,
    include_preview=False,
    *,
    owner_profile_id=None,
    build_session_id=None,
):
    coll = bpy.data.collections.get("CPC_ProfileParts")
    if not coll:
        return []
    owner_profile_id = str(owner_profile_id or "").strip()
    build_session_id = str(build_session_id or "").strip()
    parts = []
    for obj in coll.objects:
        if not obj.get("cpc_part"):
            continue
        if not include_preview and obj.get("cpc_preview"):
            continue
        if owner_profile_id and str(obj.get("cpc_owner_profile_id", "")).strip() != owner_profile_id:
            continue
        if build_session_id and str(obj.get("cpc_build_session_id", "")).strip() != build_session_id:
            continue
        parts.append(obj)
    return sorted(parts, key=lambda o: int(o.get("cpc_seq", 0)))


def _active_builder_parts(scene, settings, include_preview=False):
    """Return only the parts belonging to the current construction/edit session."""
    editing_profile_id = str(getattr(settings, "editing_profile_id", "") or "").strip()
    if editing_profile_id:
        return _builder_parts(
            scene,
            include_preview=include_preview,
            owner_profile_id=editing_profile_id,
        )

    build_session_id = str(getattr(settings, "build_session_id", "") or "").strip()
    if build_session_id:
        return _builder_parts(
            scene,
            include_preview=include_preview,
            build_session_id=build_session_id,
        )

    return []


def _reconnect_candidates(context):
    settings = _settings(context)
    active_parts = _active_builder_parts(context.scene, settings)
    selected_parts = getattr(context, "selected_objects", ()) or ()
    return junctions.choose_reconnect_candidates(active_parts, selected_parts)


def _ensure_build_session(context):
    settings = _settings(context)
    if str(getattr(settings, "editing_profile_id", "") or "").strip():
        return ""
    session_id = str(getattr(settings, "build_session_id", "") or "").strip()
    if session_id:
        return session_id

    session_id = f"build-{uuid.uuid4()}"
    settings.build_session_id = session_id

    return session_id


def _next_seq(scene, settings):
    parts = _active_builder_parts(scene, settings, include_preview=True)
    return max((int(o.get("cpc_seq", 0)) for o in parts), default=0) + 1


def _angle_2d(v):
    return math.atan2(v.y, v.x)


def _placement_overlay_title(op):
    component_id = str(getattr(op, "_component_id", "") or "").strip()
    if component_id:
        return architectural_recipes.display_name(component_id)
    obj = getattr(op, "_obj", None)
    if obj:
        return str(obj.get("cpc_primitive_name", obj.get("cpc_primitive_id", "CPC Component")))
    return "CPC Component"


def _placement_overlay_owner(op):
    owner = str(getattr(op, "_overlay_owner", "") or "")
    if not owner:
        owner = f"{getattr(op, 'bl_idname', 'cpc.modal')}:{id(op)}"
        op._overlay_owner = owner
    return owner


def _placement_overlay_lines(op, context):
    if getattr(op, "_handle_stage", None):
        return ["Drag handles • Shift Fine", "R Rotate • S Scale", "1/2 Choose overlapping handle", "Enter Confirm • Esc Cancel"]
    lines = []
    dimension_mode = getattr(op, "_dimension_mode", None)
    if getattr(op, "_component_id", "") in {"CLASSICAL_SCOTIA","SCOTIA_PROFILE"}:
        try:
            parts = getattr(op,"_parts",None) or []
            warning = json.loads(parts[0].get("cpc_parameters","{}")).get("scotia_warning","") if parts else ""
            if warning:
                lines.append("Shape warning • "+warning)
        except Exception:
            pass
    if dimension_mode:
        try:
            descriptor = op._placement_parameter_descriptor(dimension_mode)
            label = descriptor.label if descriptor else "Dimension"
            value = op._get_placement_dimension(dimension_mode)
            shown = (str(int(value)) if descriptor and descriptor.semantic=="COUNT" else f"{math.degrees(value):.2f}°" if descriptor and descriptor.semantic=="ANGLE" else f"{value:.3f}×" if descriptor and descriptor.semantic=="FACTOR" else viewport_overlay.format_length(context, value))
            lines.append(f"{label}  {shown}")
            if descriptor and descriptor.semantic == "ARC_DEPTH":
                radius = op._placement_arc_radius()
                if radius is not None:
                    lines.append(f"Radius  {viewport_overlay.format_length(context, radius)}")
            typed = str(getattr(op, "_dimension_numeric", "") or "")
            if typed:
                lines.append(f"Typed  {typed}")
        except Exception:
            pass
        try:
            siblings = placement_parameters.by_hotkey_all(op._placement_parameter_map(), dimension_mode)
            if len(siblings) > 1:
                lines.append(f"{dimension_mode} Next • Shift Fine • Type value")
            else:
                lines.append("Shift Fine • Type value • Enter / Esc")
        except Exception:
            lines.append("Shift Fine • Type value • Enter / Esc")
        return lines

    if getattr(op, "_rotate_mode", False):
        try:
            delta = math.degrees(float(op._rotation_offset) - float(op._rotate_start_offset))
            lines.append(f"Rotation Δ  {delta:.2f}°")
            typed = str(getattr(op, "_rotate_numeric", "") or "")
            if typed:
                lines.append(f"Typed  {typed}°")
        except Exception:
            pass
        lines.append("Ctrl Snap • Shift Fine • Enter / Esc")
        return lines

    lines.append(f"Wheel {float(getattr(op, '_semantic_size', 1.0)):.3f}× • A Align {'On' if getattr(op, '_auto_align', True) else 'Off'}")
    try:
        params = op._placement_parameter_map()
        component_id = getattr(op, "_component_id", "")
        values = getattr(op, "_arch_params", None) or {}
        if component_id in semantic_paths.EXTENSION_IDS:
            primary=tuple(item for item in params if item.field not in {"fillet_a","fillet_b","start_angle","end_angle"})
            shortcuts=placement_parameters.shortcut_text(primary)
            if shortcuts: lines.append(shortcuts+" • R Rotate")
            hints=architectural_recipes.extension_shortcut_lines(values,component_id)
            if hints and any(x.hotkey in {"F","J"} for x in primary):
                hints[-1]="F/J: Length → Angle → Core"
            lines.extend(hints)
            if component_id in {"STEP_PROFILE","QUIRK_BEAD"}:
                lines.append("Shift+Q Equal Steps/Quirks • M Mode")
        elif component_id == "CLASSICAL_SCOTIA" and values.get("scotia_mode") == "OPTICAL":
            lines.extend(["W Projection • H Height",
                          "D P1 X • F P1 Y • J P2 X • K P2 Y",
                          "L Start tension • T End tension • R Rotate"])
        elif component_id in architectural_recipes.DIRECTIONAL_COMPONENTS:
            primary = tuple(item for item in params if item.hotkey not in {"F","J"})
            shortcuts = placement_parameters.shortcut_text(primary)
            if shortcuts:
                lines.append(shortcuts + " • R Rotate")
            lines.extend(architectural_recipes.extension_shortcut_lines(values,component_id))
        elif component_id=="STEP_PROFILE":
            lines.extend([f"Step {values.get('step_index',1)} / {values.get('step_count',2)} • W/H Tread/Rise",
                          f"N Count • K Index • Q Equal • M {values.get('nose_mode','NONE')}",
                          "D Nose Projection • F Nose Depth"])
        elif component_id=="QUIRK_BEAD":
            equal=values.get("equal_quirks",False)
            lines.extend(["W Bead Chord • D Projection",
                          "F/J Equal Width/Depth" if equal else "F/J Start Width/Depth • H/T End Width/Depth",
                          f"Q Equal {'On' if equal else 'Off'} • M Quirks {values.get('quirk_mode','BOTH')}"])
        else:
            shortcuts = placement_parameters.shortcut_text(params)
            lines.append((shortcuts + " • " if shortcuts else "") + "R Rotate")
    except Exception:
        lines.append("R Rotate • Tab Swap End • X/Y Flip")
    if getattr(op, "_component_id", "") == "BEZIER_PROFILE":
        lines.append("Click to place and adjust handles")
    return lines

def _sync_placement_overlay(op, context, event=None):
    if event is not None:
        region = _placement_window_region(context)
        if region is not None:
            op._overlay_mouse_region = (float(event.mouse_x-region.x), float(event.mouse_y-region.y))
    mouse_region = tuple(getattr(op, "_overlay_mouse_region", (24.0, 24.0)))

    if getattr(op, "_dimension_mode", None):
        mode = "Adjust"
        try:
            descriptor = op._placement_parameter_descriptor(op._dimension_mode)
            active_field = descriptor.label if descriptor else "Dimension"
        except Exception:
            active_field = "Dimension"
    elif getattr(op, "_rotate_mode", False):
        mode = "Rotate"
        active_field = "Rotation"
    else:
        mode = "Place"
        active_field = ""

    stage = getattr(op, "_handle_stage", None)
    if stage:
        mode = "Edit Handles"
        active_field = (stage.side or stage.preferred).title()
    snap_world = None
    snap_kind = ""
    snap_label = ""
    snap_target = getattr(op, "_snap_target", None)
    if snap_target is not None:
        snap_world = tuple(snap_target)
        snap_kind = str(getattr(op, "_snap_kind", "") or "ORIGIN")
        snap_label = str(getattr(op, "_snap_label", "") or "Builder Origin")

    # Packed recipes display their real children, not their endpoint proxy.
    preview_objects = getattr(op, "_parts", None) or [getattr(op, "_obj", None)]
    preview_chains = []
    resolution = primitives.BEZIER_PROFILE_RESOLUTION if getattr(op, "_component_id", "") == "BEZIER_PROFILE" else 20
    for obj in preview_objects:
        if obj is not None:
            preview_chains.extend(geometry.sample_curve_object_world(obj, resolution=resolution))
    preview_handles = []
    if getattr(op,"_component_id",None)=="BEZIER_PROFILE" and preview_objects[0] is not None:
        from .bezier_handle_tools import handle_guides
        preview_handles=handle_guides(preview_objects[0])
    preview_endpoints = []
    proxy = getattr(op, "_obj", None)
    if proxy is not None:
        preview_endpoints = [library.object_endpoint_world(proxy, i) for i in (0, 1)]
    viewport_overlay.update_modal(
        owner=_placement_overlay_owner(op),
        title=_placement_overlay_title(op),
        mode=mode,
        active_field=active_field,
        mouse_region=mouse_region,
        snap_kind=snap_kind,
        snap_label=snap_label,
        snap_world=snap_world,
        anchor_label="End anchor" if int(getattr(op, "anchor_index", 0)) else "Start anchor",
        lines=_placement_overlay_lines(op, context),
        preview_chains=preview_chains,
        preview_endpoints=preview_endpoints,
        preview_handles=preview_handles,
        anchor_index=int(getattr(op, "anchor_index", 0)),
    )


def _placement_window_region(context):
    area = getattr(context, "area", None)
    return next((r for r in area.regions if r.type == 'WINDOW'), context.region) if area else context.region


def _begin_placement_overlay(op, context, event):
    region = _placement_window_region(context)
    op._overlay_mouse_region = (float(event.mouse_x-region.x), float(event.mouse_y-region.y)) if region else (0.0, 0.0)
    viewport_overlay.begin_modal(
        _placement_overlay_owner(op),
        title=_placement_overlay_title(op),
        mode="Place",
        mouse_region=op._overlay_mouse_region,
        area_ptr=int(context.area.as_pointer()) if context.area else 0,
        region_ptr=int(region.as_pointer()) if region else 0,
    )
    _sync_placement_overlay(op, context, event)


def _clear_placement_overlay(op):
    viewport_overlay.clear_modal(_placement_overlay_owner(op))


def _ensure_component_id(obj):
    if not obj:
        return ""
    if obj.get("cpc_parametric"):
        return primitives.ensure_component_id(obj)
    component_id = str(obj.get("cpc_component_id", "")).strip()
    if not component_id:
        component_id = f"cpc-{uuid.uuid4()}"
        obj["cpc_component_id"] = component_id
    return component_id


def _set_part_edit_anchor(obj, anchor_index):
    """Switch the fixed semantic endpoint without changing world geometry.

    Part Rotation is rebased to zero because rotations around different pivots
    cannot be represented faithfully by one cumulative scalar offset. The
    current matrix remains authoritative and future rotation offsets begin from
    this new edit-anchor state.
    """
    if not obj:
        return
    new_anchor = 1 if int(anchor_index) else 0
    current_anchor = 1 if int(obj.get("cpc_anchor_index", 0)) else 0
    if new_anchor == current_anchor:
        return
    obj["cpc_anchor_index"] = new_anchor
    if hasattr(obj, "cpc_part_rotation"):
        obj["_cpc_part_transform_initializing"] = True
        try:
            obj.cpc_part_rotation = 0.0
            obj["cpc_part_rotation_applied"] = 0.0
            obj["cpc_part_rotation_saved"] = 0.0
        finally:
            obj["_cpc_part_transform_initializing"] = False


def _curve_midpoint_world(obj, samples_per_segment=24):
    """Return the actual half-arc-length point used by hosted midpoint snapping."""
    frame = junctions.curve_frame_world(obj, 0.5)
    return frame[0] if frame else None


def _component_recipe_snapshot(parts):
    """Serialize the semantic construction recipe used for later profile re-editing."""
    records = []
    for obj in parts:
        record = {
            "id": _ensure_component_id(obj),
            "name": obj.name,
            "sequence": int(obj.get("cpc_seq", 0)),
            "primitive_id": str(obj.get("cpc_primitive_id", "")),
            "anchor_index": int(obj.get("cpc_anchor_index", 0)),
            "part_rotation": float(getattr(obj, "cpc_part_rotation", 0.0)),
            "matrix_world": [list(row) for row in obj.matrix_world],
        }
        if obj.get("cpc_custom_bezier"):
            record["component_type"] = "CUSTOM_BEZIER"
            record["custom_bezier"] = geometry.serialize_custom_bezier(obj)
        if obj.get("cpc_parameters"):
            try:
                record["parameters"] = json.loads(obj["cpc_parameters"])
            except Exception:
                record["parameters"] = str(obj["cpc_parameters"])
        role = str(obj.get("cpc_role", "") or "").strip()
        if role:
            record["role"] = role
        arch_instance_id = str(obj.get("cpc_arch_instance_id", "") or "").strip()
        if arch_instance_id:
            arch_record = {
                "component_id": str(obj.get("cpc_arch_component_id", "") or ""),
                "component_name": str(obj.get("cpc_arch_component_name", "") or ""),
                "component_group": str(obj.get("cpc_component_group", "") or ""),
                "instance_id": arch_instance_id,
                "part_index": int(obj.get("cpc_arch_part_index", 0)),
                "controller": bool(obj.get("cpc_arch_controller", False)),
            }
            if arch_record["controller"]:
                arch_record["anchor_index"] = int(obj.get("cpc_arch_anchor_index", 0))
                raw_arch = obj.get("cpc_arch_parameters", "")
                if raw_arch:
                    try:
                        arch_record["parameters"] = json.loads(raw_arch)
                    except Exception:
                        arch_record["parameters"] = str(raw_arch)
            record["architectural_component"] = arch_record
        start_junction = junctions.endpoint_id(obj, 0)
        end_junction = junctions.endpoint_id(obj, 1)
        if start_junction or end_junction:
            record["junctions"] = {
                "start": start_junction,
                "end": end_junction,
            }
        hosted = {}
        for endpoint, key in ((0, "start"), (1, "end")):
            attachment = junctions.hosted_attachment(obj, endpoint)
            if attachment:
                hosted[key] = dict(attachment)
        if hosted:
            record["hosted_attachments"] = hosted
        records.append(record)
    return records


def _ensure_profile_id(profile):
    if not profile:
        return ""
    profile_id = str(profile.get("cpc_profile_id", "")).strip()
    if not profile_id:
        profile_id = f"profile-{uuid.uuid4()}"
        profile["cpc_profile_id"] = profile_id
    return profile_id


def _profile_for_id(profile_id):
    profile_id = str(profile_id or "").strip()
    if not profile_id:
        return None
    for obj in bpy.data.objects:
        if obj.type == 'CURVE' and str(obj.get("cpc_profile_id", "")).strip() == profile_id:
            return obj
    return None


def _remove_part_object(obj):
    if not obj or obj.name not in bpy.data.objects:
        return
    data = obj.data if obj.type == 'CURVE' else None
    bpy.data.objects.remove(obj, do_unlink=True)
    if data and data.users == 0 and data.name in bpy.data.curves:
        bpy.data.curves.remove(data)


def _recipe_records(profile):
    if not profile:
        return []
    raw = profile.get("cpc_recipe_json", "")
    if not raw:
        return []
    try:
        records = json.loads(raw)
    except Exception:
        return []
    return records if isinstance(records, list) else []


def _recipe_profile_frame(profile):
    """Return the normalized frame required by the 0.4.0+ recipe contract."""
    if not profile:
        raise profile_transforms.ProfileTransformError("No CPC profile supplied")
    raw = str(profile.get("cpc_recipe_frame_json", "") or "").strip()
    if not raw:
        raise profile_transforms.ProfileTransformError("Profile has no normalized recipe frame")
    return profile_transforms.matrix_from_json(raw)


def _restore_recipe_parts(context, profile, *, placement_matrix=None):
    """Restore 0.4.0+ parametric construction parts from normalized recipe data."""
    records = _recipe_records(profile)
    if not records:
        return [], ["Profile has no usable construction recipe"]

    recipe_version = int(profile.get("cpc_recipe_version", 0))
    try:
        records=profile_presets.migrate_recipe_records(records,recipe_version)
    except Exception as exc:
        return [], [f"Cannot reopen recipe: {exc}"]

    try:
        placement = (
            placement_matrix.copy()
            if isinstance(placement_matrix, Matrix)
            else (
                profile_transforms.matrix_from_data(placement_matrix)
                if placement_matrix is not None
                else _recipe_profile_frame(profile)
            )
        )
    except Exception as exc:
        return [], [f"Could not read normalized profile frame: {exc}"]

    profile_id = _ensure_profile_id(profile)
    coll = library.ensure_builder_collection(context.scene)
    warnings = []
    # Stage the replacement alongside the existing working objects. Retire
    # them only after every record is reconstructed successfully.
    existing=list(_builder_parts(context.scene,include_preview=True,owner_profile_id=profile_id))
    staged=[]
    restored = []
    try:
        for record in sorted(records, key=lambda item: int(item.get("sequence", 0))):
            component_id = str(record.get("id", "")).strip() or f"cpc-{uuid.uuid4()}"
            component_type = str(record.get("component_type", "") or "").strip().upper()
            custom_spec = record.get("custom_bezier") if isinstance(record.get("custom_bezier"), dict) else None
            primitive_id = str(record.get("primitive_id", "") or "").strip()


            if component_type == "CUSTOM_BEZIER" or custom_spec is not None:
                try:
                    obj = geometry.create_custom_bezier_part(
                        str(record.get("name", "Custom Bezier")),
                        custom_spec or {},
                        coll,
                    )
                except Exception as exc:
                    warnings.append(f"Could not restore custom Bézier '{record.get('name', component_id)}': {exc}")
                    continue
            else:
                if not primitive_id:
                    warnings.append(f"Recipe record '{record.get('name', component_id)}' has no primitive_id")
                    continue
                params = record.get("parameters", {})
                if not isinstance(params, dict):
                    params = {}
                try:
                    obj = primitives.create_object(
                        primitive_id,
                        float(params.get("width", 0.05)),
                        float(params.get("height", 0.025)),
                        shape_mode=str(params.get("shape_mode", "CIRCLE")),
                        bias=float(params.get("bias", 0.5)),
                        fullness=float(params.get("fullness", 1.0)),
                        concave_fullness=float(params.get("concave_fullness", 1.0)),
                        convex_fullness=float(params.get("convex_fullness", 1.0)),
                        arc_construction_mode=str(params.get("arc_construction_mode", "ARC_DEPTH")),
                        scotia_options=params,
                        arc_depth=float(params.get(
                            "arc_depth",
                            primitive_geometry.default_arc_depth_for_primitive(
                                primitive_id, float(params.get("width", 0.05))
                            ),
                        )),
                    )
                except Exception as exc:
                    warnings.append(f"Could not restore {primitive_id}: {exc}")
                    continue
                library.relink_object(obj, coll)

            staged.append(obj)
            obj["cpc_restore_requested_name"] = str(record.get("name",obj.name))
            obj["cpc_part"] = True
            obj["cpc_preview"] = False
            obj["cpc_component_id"] = component_id
            obj["cpc_owner_profile_id"] = profile_id
            obj.pop("cpc_build_session_id", None)

            role = str(record.get("role", "") or "").strip()
            if role:
                obj["cpc_role"] = role
            else:
                obj.pop("cpc_role", None)

            arch_record = record.get("architectural_component") if isinstance(record.get("architectural_component"), dict) else None
            if arch_record and arch_record.get("instance_id"):
                obj["cpc_arch_component"] = True
                obj["cpc_arch_component_id"] = str(arch_record.get("component_id", ""))
                obj["cpc_arch_component_name"] = str(arch_record.get("component_name", ""))
                saved_group = str(arch_record.get("component_group", "") or "")
                obj["cpc_component_group"] = saved_group or architectural_recipes.component_group(obj["cpc_arch_component_id"])
                obj["cpc_arch_instance_id"] = str(arch_record.get("instance_id"))
                obj["cpc_arch_part_index"] = int(arch_record.get("part_index", 0))
                obj["cpc_arch_controller"] = bool(arch_record.get("controller", False))
                if obj["cpc_arch_controller"]:
                    obj["cpc_arch_anchor_index"] = 1 if int(arch_record.get("anchor_index", 0)) else 0
                    arch_params = record.get("parameters") if arch_record.get("parameter_source")=="COMPONENT" else arch_record.get("parameters")
                    if isinstance(arch_params, dict):
                        obj["cpc_arch_parameters"] = json.dumps(arch_params, sort_keys=True)
            else:
                for key in (
                    "cpc_arch_component", "cpc_arch_component_id", "cpc_arch_component_name",
                    "cpc_arch_instance_id", "cpc_arch_part_index", "cpc_arch_controller",
                    "cpc_arch_anchor_index", "cpc_arch_parameters", "cpc_component_group",
                ):
                    obj.pop(key, None)

            obj["cpc_seq"] = int(record.get("sequence", len(restored) + 1))
            obj["cpc_anchor_index"] = 1 if int(record.get("anchor_index", 0)) else 0
            rotation_offset = float(record.get("part_rotation", 0.0) or 0.0)
            obj["_cpc_part_transform_initializing"] = True
            try:
                obj.cpc_part_rotation = rotation_offset
                obj["cpc_part_rotation_applied"] = rotation_offset
                obj["cpc_part_rotation_saved"] = rotation_offset
            finally:
                obj["_cpc_part_transform_initializing"] = False

            junction_record = record.get("junctions") if isinstance(record.get("junctions"), dict) else {}
            junctions.set_endpoint_id(obj, 0, junction_record.get("start", ""))
            junctions.set_endpoint_id(obj, 1, junction_record.get("end", ""))
            junctions.clear_hosted_attachment(obj, 0)
            junctions.clear_hosted_attachment(obj, 1)
            hosted_record = record.get("hosted_attachments") if isinstance(record.get("hosted_attachments"), dict) else {}
            for endpoint, key in ((0, "start"), (1, "end")):
                attachment = hosted_record.get(key)
                if isinstance(attachment, dict):
                    junctions.set_hosted_record(obj, endpoint, attachment)

            try:
                matrix = profile_transforms.recipe_record_world_matrix(record, placement)
                if matrix is None:
                    raise profile_transforms.ProfileTransformError("recipe record has no matrix_profile")
                obj.matrix_world = matrix
            except Exception as exc:
                warnings.append(f"Could not restore transform for {obj.name}: {exc}")

            obj.hide_set(False)
            obj.hide_render = False
            obj.show_in_front = True
            restored.append(obj)

    except Exception as exc:
        warnings.append(f"Could not stage recipe: {exc}")
    if warnings or len(restored)!=len(records):
        for obj in staged:
            _remove_part_object(obj)
        return [], warnings or ["Incomplete recipe; previous working parts retained"]
    for obj in existing:
        _remove_part_object(obj)
    for obj in restored:
        obj.name = str(obj.pop("cpc_restore_requested_name",obj.name))
    architectural_components.restore_loaded_instances(restored)
    return restored, []


def _refresh_profile_dependents(context, profile):
    """Force bevel users to reevaluate after profile-data transforms."""
    if not profile or profile.type != 'CURVE':
        return
    profile.data.update_tag()
    profile.update_tag()
    for obj in bpy.data.objects:
        if obj.type != 'CURVE' or obj == profile:
            continue
        data = obj.data
        if getattr(data, "bevel_object", None) == profile:
            data.update_tag()
            obj.update_tag()
    try:
        context.view_layer.update()
    except Exception:
        pass
    wm = getattr(context, "window_manager", None)
    if wm:
        for window in wm.windows:
            screen = window.screen
            if screen:
                for area in screen.areas:
                    if area.type == 'VIEW_3D':
                        area.tag_redraw()


class CPC_OT_PlacePart(Operator):
    bl_idname = "cpc.place_part"
    bl_label = "Place Profile Part"
    bl_description = "Place a parametric architectural profile component with snapping, flipping, scaling and free rotation"
    bl_options = {'REGISTER', 'UNDO', 'BLOCKING'}

    anchor_index: IntProperty(default=0, min=0, max=1, options={'HIDDEN'})

    _obj = None
    _scale = 1.0
    _semantic_size = 1.0
    _flip_x = False
    _flip_y = False
    _rotation_offset = 0.0
    _auto_align = True
    _snap_hit = None
    _snap_target = None
    _initial_part_name = ""
    _current_target = None
    _current_outward = None

    _rotate_mode = False
    _rotate_start_mouse_x = 0
    _rotate_last_mouse_x = 0
    _rotate_raw_delta = 0.0
    _rotate_start_offset = 0.0
    _rotate_numeric = ""
    _rotate_target = None
    _rotate_outward = None
    _hold_target_after_rotate = False
    _hold_mouse_region = None

    _dimension_mode = None
    _dimension_field = ""
    _dimension_start_mouse_x = 0
    _dimension_last_mouse_x = 0
    _dimension_raw_delta = 0.0
    _dimension_start_value = 0.0
    _dimension_target = None
    _dimension_outward = None

    @classmethod
    def poll(cls, context):
        return context.area and context.area.type == 'VIEW_3D' and context.scene is not None and context.mode == 'OBJECT'

    def _cleanup(self, context, remove=True):
        context.workspace.status_text_set(None)
        _clear_placement_overlay(self)
        if remove and self._obj and self._obj.name in bpy.data.objects:
            data = self._obj.data if self._obj.type == 'CURVE' else None
            bpy.data.objects.remove(self._obj, do_unlink=True)
            if data and data.users == 0 and data.name in bpy.data.curves:
                bpy.data.curves.remove(data)
        self._obj = None

    def _mouse_to_builder_plane(self, context, event):
        region = _placement_window_region(context)
        rv3d = context.space_data.region_3d
        coord = Vector((event.mouse_x-region.x, event.mouse_y-region.y))
        ray_origin = view3d_utils.region_2d_to_origin_3d(region, rv3d, coord)
        ray_dir = view3d_utils.region_2d_to_vector_3d(region, rv3d, coord)
        plane_point = context.scene.cursor.location.copy()
        plane_normal = Vector((0.0, 0.0, 1.0))
        hit = mu_geometry.intersect_line_plane(
            ray_origin,
            ray_origin + ray_dir * 100000.0,
            plane_point,
            plane_normal,
            False,
        )
        if hit is None:
            return view3d_utils.region_2d_to_location_3d(region, rv3d, coord, plane_point)
        return hit

    def _nearest_snap(self, context, event, *, region=None, mouse2d=None, origin=None, free_target=None, plane_tolerance=None, candidate_filter=None):
        """Return the best CPC placement snap using semantic priority first.

        Candidate tuple:
            (priority, pixel_distance, world, outward, endpoint_hit, kind, label)

        Endpoint/origin targets are explicit construction anchors, tangent
        continuation comes next, and component midpoints are a lower-priority
        convenience. Endpoint snaps create endpoint junctions; midpoint snaps
        create persistent hosted attachments for Maintain Connected behavior.
        """
        region = region if region is not None else _placement_window_region(context)
        rv3d = context.space_data.region_3d
        mouse2d = Vector((event.mouse_x-region.x, event.mouse_y-region.y)) if mouse2d is None else Vector(mouse2d)
        origin = context.scene.cursor.location.copy() if origin is None else origin.copy()
        settings = _settings(context)
        viewport_overlay._STATE.axis_refs=()
        if getattr(event,"alt",False):
            return None
        max_px = float(settings.snap_pixels)
        axis_refs=[origin]
        candidates = []

        def add_candidate(priority, world, outward, hit, kind, label):
            if plane_tolerance is not None and abs(world.z-origin.z) > plane_tolerance:
                return
            if candidate_filter is not None and not candidate_filter(hit, kind):
                return
            screen = view3d_utils.location_3d_to_region_2d(region, rv3d, world, default=None)
            if screen is None:
                return
            dist = (mouse2d - screen).length
            if dist <= max_px:
                candidates.append((int(priority), float(dist), world.copy(), outward.copy() if outward is not None else None, hit, kind, label))

        # Builder origin is an explicit anchor and therefore shares endpoint priority.
        if settings.snap_endpoints:
            add_candidate(0, origin, None, None, "ORIGIN", "Builder Origin")

        if free_target is None:
            try:
                free_target = self._mouse_to_builder_plane(context, event)
            except Exception:
                free_target = None

        for obj in _active_builder_parts(context.scene, _settings(context)):
            if obj == self._obj:
                continue
            start = library.object_endpoint_world(obj, 0)
            end = library.object_endpoint_world(obj, 1)

            for endpoint, world in ((0, start), (1, end)):
                if candidate_filter is None:
                    axis_refs.append(world)
                outward = library.object_endpoint_outward_world(obj, endpoint)
                if settings.snap_endpoints:
                    add_candidate(0, world, outward, (obj, endpoint), "ENDPOINT", f"Endpoint • {obj.name} • {'End' if endpoint else 'Start'}")

                # Tangent continuation is a semantic construction ray.  Project
                # the current builder-plane mouse point onto the outward ray and
                # only offer points in the continuation direction.
                if settings.snap_tangents and free_target is not None and outward is not None and outward.length > 1.0e-8:
                    tangent = outward.normalized()
                    along = (free_target - world).dot(tangent)
                    if along > 1.0e-6:
                        tangent_world = world + tangent * along
                        add_candidate(1, tangent_world, outward, None, "TANGENT", f"Tangent • {obj.name} • {'End' if endpoint else 'Start'}")

            midpoint = _curve_midpoint_world(obj) if settings.snap_midpoints else None
            if midpoint is not None:
                primitive_id = str(obj.get("cpc_primitive_id", ""))
                if primitive_id == 'LINE':
                    midpoint_label = "Midpoint"
                elif primitive_id in {'OVOLO', 'CAVETTO', 'TORUS'}:
                    midpoint_label = "Arc Midpoint"
                elif primitive_id in {'CYMA_RECTA', 'CYMA_REVERSA'}:
                    midpoint_label = "Curve Midpoint"
                else:
                    midpoint_label = "Curve Midpoint"
                host_hit = {
                    "type": "HOSTED",
                    "host": obj,
                    "kind": "MIDPOINT",
                    "fraction": 0.5,
                }
                add_candidate(2, midpoint, None, host_hit, "MIDPOINT", f"{midpoint_label} • {obj.name}")

        if candidates and (not getattr(event,"ctrl",False) or candidate_filter is not None):
            return min(candidates, key=lambda c: (c[0], c[1]))
        # Grid is a positional fallback, never a semantic junction or tangent.
        # Unlike endpoint snaps, grid quantization does not depend on zoom.
        if (free_target is not None and candidate_filter is None and getattr(settings,"snap_axes",False)
                and not getattr(event,"ctrl",False)):
            grid=(origin,construction_snap.grid_step(settings,event)) if settings.snap_grid else None
            target,refs,label=construction_snap.aligned_target(free_target,axis_refs,
                lambda pt:view3d_utils.location_3d_to_region_2d(region,rv3d,pt),max_px,
                axes=True,endpoints=False,grid=grid)
            if refs:
                viewport_overlay._STATE.axis_refs=tuple(refs)
                return (3,0.,target,None,None,"AXIS",label)
        if (settings.snap_grid or getattr(event,"ctrl",False)) and free_target is not None:
            target = Vector(construction_snap.snap_xy(
                free_target, origin, construction_snap.grid_step(settings,event)))
            label = "Grid • " + interaction_units.format_length(context, construction_snap.grid_step(settings,event))
            return (3, 0.0, target, None, None, "GRID", label)
        return None

    def _orient_preview(self, context, target_world, outward=None):
        local_anchor = library.curve_endpoint_local(self._obj, self.anchor_index)
        local_interior = library.curve_endpoint_interior_dir_local(self._obj, self.anchor_index)

        sx = self._scale * (-1.0 if self._flip_x else 1.0)
        sy = self._scale * (-1.0 if self._flip_y else 1.0)
        scale_m = Matrix.Diagonal((sx, sy, self._scale, 1.0))

        scaled_dir = scale_m.to_3x3() @ local_interior
        angle = self._rotation_offset
        if self._auto_align and outward is not None and outward.length > 1e-8 and scaled_dir.length > 1e-8:
            angle += _angle_2d(outward) - _angle_2d(scaled_dir)

        rotation_m = Matrix.Rotation(angle, 4, 'Z')
        orient = rotation_m @ scale_m
        anchor_offset = (orient @ local_anchor.to_4d()).to_3d()
        location = target_world - anchor_offset
        self._obj.matrix_world = Matrix.Translation(location) @ orient

    def _update_preview(self, context, event):
        free_target = self._mouse_to_builder_plane(context, event)
        snap = self._nearest_snap(context, event)
        if snap:
            _priority, _dist, target, outward, hit, kind, label = snap
            self._snap_target = target
            self._snap_hit = hit
            self._snap_kind = kind
            self._snap_label = label
            self._current_target = target.copy()
            self._current_outward = outward.copy() if outward is not None else None
            self._orient_preview(context, target, outward)
        else:
            self._snap_target = None
            self._snap_hit = None
            self._snap_kind = ""
            self._snap_label = ""
            self._current_target = free_target.copy()
            self._current_outward = None
            self._orient_preview(context, free_target, None)
        _sync_placement_overlay(self, context, event)

    def _refresh_preview(self, context, event):
        if self._hold_target_after_rotate and self._current_target is not None:
            self._orient_preview(context, self._current_target, self._current_outward)
            _sync_placement_overlay(self, context, event)
        else:
            self._update_preview(context, event)

    def _begin_rotation(self, context, event):
        if self._current_target is None:
            self._current_target = self._mouse_to_builder_plane(context, event)
        self._rotate_mode = True
        self._rotate_start_mouse_x = event.mouse_region_x
        self._rotate_last_mouse_x = event.mouse_region_x
        self._rotate_raw_delta = 0.0
        self._rotate_start_offset = self._rotation_offset
        self._rotate_numeric = ""
        self._rotate_target = self._current_target.copy()
        self._rotate_outward = self._current_outward.copy() if self._current_outward is not None else None
        _sync_placement_overlay(self, context, event)

    def _hold_rotation_target(self, event):
        self._hold_target_after_rotate = True
        self._hold_mouse_region = Vector((event.mouse_region_x, event.mouse_region_y))
        self._current_target = self._rotate_target.copy() if self._rotate_target is not None else self._current_target
        self._current_outward = self._rotate_outward.copy() if self._rotate_outward is not None else None

    def _rotation_status(self, context):
        angle_degrees = math.degrees(self._rotation_offset - self._rotate_start_offset)
        typed = f" | Typed: {self._rotate_numeric}°" if self._rotate_numeric else ""
        context.workspace.status_text_set(
            f"Rotate Δ {angle_degrees:.2f}°{typed} | Ctrl Snap {_settings(context).rotation_snap_degrees:g}° • Shift Fine • Type angle • Enter / Esc"
        )

    def _apply_rotation_from_mouse(self, context, event):
        dx = event.mouse_region_x - self._rotate_last_mouse_x
        self._rotate_last_mouse_x = event.mouse_region_x
        sensitivity = 0.005
        if event.shift:
            sensitivity *= 0.2
        self._rotate_raw_delta += dx * sensitivity
        delta = self._rotate_raw_delta
        if event.ctrl:
            snap = math.radians(max(1.0, _settings(context).rotation_snap_degrees))
            delta = round(delta / snap) * snap
        self._rotation_offset = self._rotate_start_offset + delta
        self._orient_preview(context, self._rotate_target, self._rotate_outward)

    def _apply_numeric_rotation(self, context):
        if not self._rotate_numeric or self._rotate_numeric in {'-', '.', '-.'}:
            return
        try:
            value = float(self._rotate_numeric)
        except ValueError:
            return
        self._rotation_offset = self._rotate_start_offset + math.radians(value)
        self._orient_preview(context, self._rotate_target, self._rotate_outward)

    @staticmethod
    def _numeric_char(event):
        if getattr(event,"ascii","") and event.ascii in "0123456789.-":
            return event.ascii
        mapping = {
            'ZERO': '0', 'ONE': '1', 'TWO': '2', 'THREE': '3', 'FOUR': '4',
            'FIVE': '5', 'SIX': '6', 'SEVEN': '7', 'EIGHT': '8', 'NINE': '9',
            'NUMPAD_0': '0', 'NUMPAD_1': '1', 'NUMPAD_2': '2', 'NUMPAD_3': '3',
            'NUMPAD_4': '4', 'NUMPAD_5': '5', 'NUMPAD_6': '6', 'NUMPAD_7': '7',
            'NUMPAD_8': '8', 'NUMPAD_9': '9', 'PERIOD': '.', 'NUMPAD_PERIOD': '.',
            'MINUS': '-', 'NUMPAD_MINUS': '-',
        }
        return mapping.get(event.type, '')

    def _rotation_modal(self, context, event):
        self._rotation_status(context)

        if event.type == 'MOUSEMOVE':
            if not self._rotate_numeric:
                self._apply_rotation_from_mouse(context, event)
            _sync_placement_overlay(self, context, event)
            context.area.tag_redraw()
            return {'RUNNING_MODAL'}

        if event.value == 'PRESS':
            if event.type in {'ESC', 'RIGHTMOUSE'}:
                self._rotation_offset = self._rotate_start_offset
                self._orient_preview(context, self._rotate_target, self._rotate_outward)
                self._rotate_mode = False
                self._rotate_numeric = ""
                self._hold_rotation_target(event)
                _sync_placement_overlay(self, context, event)
                return {'RUNNING_MODAL'}

            if event.type in {'LEFTMOUSE', 'RET', 'NUMPAD_ENTER', 'R'}:
                self._apply_numeric_rotation(context)
                self._rotate_mode = False
                self._rotate_numeric = ""
                self._hold_rotation_target(event)
                _sync_placement_overlay(self, context, event)
                return {'RUNNING_MODAL'}

            if event.type == 'BACK_SPACE':
                self._rotate_numeric = self._rotate_numeric[:-1]
                if self._rotate_numeric:
                    self._apply_numeric_rotation(context)
                else:
                    self._rotation_offset = self._rotate_start_offset
                    self._rotate_raw_delta = 0.0
                    self._rotate_last_mouse_x = event.mouse_region_x
                    self._orient_preview(context, self._rotate_target, self._rotate_outward)
                _sync_placement_overlay(self, context, event)
                return {'RUNNING_MODAL'}

            char = self._numeric_char(event)
            if char:
                if char == '-' and self._rotate_numeric:
                    return {'RUNNING_MODAL'}
                if char == '.' and '.' in self._rotate_numeric:
                    return {'RUNNING_MODAL'}
                self._rotate_numeric += char
                self._apply_numeric_rotation(context)
                _sync_placement_overlay(self, context, event)
                return {'RUNNING_MODAL'}

        return {'RUNNING_MODAL'}

    def _placement_parameter_map(self):
        if not self._obj or not self._obj.get("cpc_parametric"):
            return ()
        return placement_parameters.basic_parameters(
            str(self._obj.get("cpc_primitive_id", "")),
            arc_mode=str(getattr(self._obj, "cpc_param_arc_construction_mode", "ARC_DEPTH")),
            shape_mode=str(getattr(self._obj, "cpc_param_shape_mode", "CIRCLE")),
        )

    def _placement_parameter_descriptor(self, mode):
        params = self._placement_parameter_map()
        field_name = str(getattr(self, "_dimension_field", "") or "")
        if field_name and str(getattr(self, "_dimension_mode", "") or "").upper() == str(mode or "").upper():
            for item in placement_parameters.by_hotkey_all(params, mode):
                if item.field == field_name:
                    return item
        return placement_parameters.by_hotkey(params, mode)

    def _get_placement_dimension(self, mode):
        descriptor = self._placement_parameter_descriptor(mode)
        if descriptor is None:
            raise KeyError(mode)
        return float(getattr(self._obj, "cpc_param_" + descriptor.field))

    def _placement_arc_radius(self):
        params = self._placement_parameter_map()
        active_desc = self._placement_parameter_descriptor(getattr(self, "_dimension_mode", None))
        depth_desc = active_desc if active_desc and active_desc.semantic == "ARC_DEPTH" else next((item for item in params if item.semantic == "ARC_DEPTH"), None)
        width_desc = next((item for item in params if item.semantic == "WIDTH_OR_CHORD"), None)
        if depth_desc is None or width_desc is None:
            return None
        try:
            primitive_id = str(self._obj.get("cpc_primitive_id", ""))
            depth = float(getattr(self._obj, "cpc_param_" + depth_desc.field))
            if primitive_id in {"CYMA_RECTA", "CYMA_REVERSA"}:
                orientation = "RECTA" if primitive_id == "CYMA_RECTA" else "REVERSA"
                solution = compound_geometry.solve_cyma_from_primary_depth(
                    float(self._obj.cpc_param_width),
                    float(self._obj.cpc_param_height),
                    depth,
                    orientation=orientation,
                )
                return solution.first.radius
            chord_field = depth_desc.chord_field or width_desc.field
            chord = float(getattr(self._obj, "cpc_param_" + chord_field))
            return primitive_geometry.arc_radius_from_chord_depth(chord, depth)
        except Exception:
            return None

    def _set_placement_dimension(self, context, mode, value):
        descriptor = self._placement_parameter_descriptor(mode)
        if descriptor is None:
            return
        value = max(float(value), 1.0e-6)
        attr_name = "cpc_param_" + descriptor.field
        self._obj["_cpc_param_initializing"] = True
        try:
            setattr(self._obj, attr_name, value)
        finally:
            self._obj["_cpc_param_initializing"] = False

        primitives.update_object_geometry(
            self._obj,
            width=self._obj.cpc_param_width,
            height=self._obj.cpc_param_height,
            shape_mode=self._obj.cpc_param_shape_mode,
            bias=self._obj.cpc_param_bias,
            fullness=self._obj.cpc_param_fullness,
            concave_fullness=self._obj.cpc_param_concave_fullness,
            convex_fullness=self._obj.cpc_param_convex_fullness,
            arc_construction_mode=self._obj.cpc_param_arc_construction_mode,
            arc_depth=self._obj.cpc_param_arc_depth,
            preserve_anchor=False,
            propagate_connected=False,
        )
        if self._dimension_target is not None:
            self._orient_preview(context, self._dimension_target, self._dimension_outward)

    def _resize_preview_semantic(self, context, factor):
        """Uniformly resize preview construction dimensions; never Object Scale."""
        if not self._obj:
            return False
        state = viewport_semantics.capture_uniform_resize_state(self._obj)
        if not state:
            return False
        if not viewport_semantics.apply_uniform_resize_state(
            self._obj,
            state,
            factor,
            context,
            preserve_anchor=False,
            propagate_connected=False,
        ):
            return False
        self._semantic_size = max(0.00001, float(self._semantic_size) * float(factor))
        self._scale = 1.0
        if self._current_target is not None:
            self._orient_preview(context, self._current_target, self._current_outward)
        return True

    def _begin_dimension_adjust(self, context, event, mode):
        descriptors = placement_parameters.by_hotkey_all(self._placement_parameter_map(), mode)
        if not descriptors:
            return False
        if self._current_target is None:
            self._current_target = self._mouse_to_builder_plane(context, event)
        self._dimension_mode = mode
        self._dimension_field = descriptors[0].field
        self._dimension_start_mouse_x = event.mouse_region_x
        self._dimension_last_mouse_x = event.mouse_region_x
        self._dimension_raw_delta = 0.0
        self._dimension_start_value = self._get_placement_dimension(mode)
        self._packed_dimension_baseline = (dict(self._arch_params)
            if getattr(self, "_arch_params", None) is not None else None)
        self._dimension_numeric = ""
        self._dimension_target = self._current_target.copy()
        self._dimension_outward = self._current_outward.copy() if self._current_outward is not None else None
        _sync_placement_overlay(self, context, event)
        return True

    def _cycle_dimension_descriptor(self, context, event):
        descriptors = placement_parameters.by_hotkey_all(self._placement_parameter_map(), self._dimension_mode)
        if len(descriptors) < 2:
            return False
        current = self._placement_parameter_descriptor(self._dimension_mode)
        try:
            index = next(i for i, item in enumerate(descriptors) if current and item.field == current.field)
        except StopIteration:
            index = -1
        self._dimension_field = descriptors[(index + 1) % len(descriptors)].field
        self._dimension_start_mouse_x = event.mouse_region_x
        self._dimension_last_mouse_x = event.mouse_region_x
        self._dimension_raw_delta = 0.0
        self._dimension_start_value = self._get_placement_dimension(self._dimension_mode)
        self._packed_dimension_baseline = (dict(self._arch_params)
            if getattr(self, "_arch_params", None) is not None else None)
        self._dimension_numeric = ""
        _sync_placement_overlay(self, context, event)
        return True

    def _dimension_status(self, context):
        descriptor = self._placement_parameter_descriptor(self._dimension_mode)
        label = descriptor.label if descriptor else "Dimension"
        value = self._get_placement_dimension(self._dimension_mode)
        typed = str(getattr(self, "_dimension_numeric", "") or "")
        suffix = f" | Typed {typed}" if typed else ""
        siblings = placement_parameters.by_hotkey_all(self._placement_parameter_map(), self._dimension_mode)
        cycle_hint = f" • {self._dimension_mode} Next" if len(siblings) > 1 else ""
        shown = (str(int(value)) if descriptor and descriptor.semantic=="COUNT" else f"{math.degrees(value):.2f}°" if descriptor and descriptor.semantic=="ANGLE" else f"{value:.3f}×" if descriptor and descriptor.semantic=="FACTOR" else viewport_overlay.format_length(context, value))
        context.workspace.status_text_set(
            f"{label}: {shown}{suffix} | Shift Fine{cycle_hint} • Type value • Enter / Esc"
        )

    def _apply_dimension_from_mouse(self, context, event):
        dx = event.mouse_region_x - self._dimension_last_mouse_x
        self._dimension_last_mouse_x = event.mouse_region_x
        sensitivity = 0.01 * (0.2 if event.shift else 1.0)
        self._dimension_raw_delta += dx * sensitivity
        descriptor = self._placement_parameter_descriptor(self._dimension_mode)
        if descriptor and descriptor.semantic=="COUNT":
            value=max(1,round(self._dimension_start_value+self._dimension_raw_delta*15))
        elif descriptor and descriptor.semantic == "ANGLE":
            value = self._dimension_start_value + self._dimension_raw_delta * 0.5
        elif descriptor and descriptor.semantic == "SIGNED_LENGTH":
            scale = max(abs(self._dimension_start_value), float(self._arch_params["height"])*.1)
            value = self._dimension_start_value + scale*self._dimension_raw_delta
        else:
            value = self._dimension_start_value * math.exp(self._dimension_raw_delta)
        self._set_placement_dimension(context, self._dimension_mode, value)

    def _dimension_modal(self, context, event):
        self._dimension_status(context)
        if event.type == 'MOUSEMOVE' and not str(getattr(self, "_dimension_numeric", "") or ""):
            self._apply_dimension_from_mouse(context, event)
            _sync_placement_overlay(self, context, event)
            context.area.tag_redraw()
            return {'RUNNING_MODAL'}
        if event.value == 'PRESS':
            if event.type == self._dimension_mode:
                typed = str(getattr(self, "_dimension_numeric", "") or "").strip()
                if typed:
                    try:
                        descriptor = self._placement_parameter_descriptor(self._dimension_mode)
                        if descriptor and descriptor.semantic == "ANGLE":
                            value = semantic_gestures.parse_angle_degrees(typed)
                        elif descriptor and descriptor.semantic in {"FACTOR","COUNT"}:
                            value = semantic_gestures.parse_positive_factor(typed)
                        else:
                            value = interaction_units.parse_length(
                                context, typed, reference_value=self._get_placement_dimension(self._dimension_mode)
                            )
                        self._set_placement_dimension(context, self._dimension_mode, value)
                    except Exception as exc:
                        self.report({'WARNING'}, f"Invalid dimension: {exc}")
                        _sync_placement_overlay(self, context, event)
                        return {'RUNNING_MODAL'}
                if self._cycle_dimension_descriptor(context, event):
                    return {'RUNNING_MODAL'}
            # A different direct shortcut switches fields without another
            # click. Do not consume letters while a typed unit is in progress.
            if (event.type != self._dimension_mode and
                event.type in placement_parameters.HOTKEY_ORDER and
                not str(getattr(self, "_dimension_numeric", "") or "") and
                placement_parameters.by_hotkey(self._placement_parameter_map(),event.type)):
                self._begin_dimension_adjust(context,event,event.type)
                return {'RUNNING_MODAL'}
            if event.type in {'ESC', 'RIGHTMOUSE'}:
                if getattr(self, "_packed_dimension_baseline", None) is not None:
                    self._arch_params = dict(self._packed_dimension_baseline)
                    self._local_matrices = architectural_components.refresh_preview(
                        self._obj, self._parts, self._component_id, self._arch_params)
                    self._orient_preview(context,self._dimension_target,self._dimension_outward)
                else:
                    self._set_placement_dimension(context, self._dimension_mode, self._dimension_start_value)
                self._packed_dimension_baseline = None
                self._dimension_mode = None
                self._dimension_field = ""
                self._dimension_numeric = ""
                self._hold_target_after_rotate = True
                self._hold_mouse_region = Vector((event.mouse_region_x, event.mouse_region_y))
                _sync_placement_overlay(self, context, event)
                return {'RUNNING_MODAL'}
            if event.type == 'BACK_SPACE':
                self._dimension_numeric = str(getattr(self, "_dimension_numeric", "") or "")[:-1]
                _sync_placement_overlay(self, context, event)
                return {'RUNNING_MODAL'}
            if event.type == 'DEL':
                self._dimension_numeric = ""
                _sync_placement_overlay(self, context, event)
                return {'RUNNING_MODAL'}
            char = str(getattr(event, "unicode", "") or "")
            if char and char in "0123456789.+-/ '\"mMcC":
                self._dimension_numeric = str(getattr(self, "_dimension_numeric", "") or "") + char
                _sync_placement_overlay(self, context, event)
                return {'RUNNING_MODAL'}
            if event.type in {'RET', 'NUMPAD_ENTER'}:
                typed = str(getattr(self, "_dimension_numeric", "") or "").strip()
                if typed:
                    try:
                        descriptor = self._placement_parameter_descriptor(self._dimension_mode)
                        if descriptor and descriptor.semantic == "ANGLE":
                            value = semantic_gestures.parse_angle_degrees(typed)
                        elif descriptor and descriptor.semantic in {"FACTOR","COUNT"}:
                            value = semantic_gestures.parse_positive_factor(typed)
                        else:
                            value = interaction_units.parse_length(
                                context, typed, reference_value=self._get_placement_dimension(self._dimension_mode)
                            )
                        self._set_placement_dimension(context, self._dimension_mode, value)
                    except Exception as exc:
                        self.report({'WARNING'}, f"Invalid dimension: {exc}")
                        _sync_placement_overlay(self, context, event)
                        return {'RUNNING_MODAL'}
                self._packed_dimension_baseline = None
                self._dimension_mode = None
                self._dimension_field = ""
                self._dimension_numeric = ""
                self._hold_target_after_rotate = True
                self._hold_mouse_region = Vector((event.mouse_region_x, event.mouse_region_y))
                _sync_placement_overlay(self, context, event)
                return {'RUNNING_MODAL'}
            if event.type == 'LEFTMOUSE':
                self._packed_dimension_baseline = None
                self._dimension_mode = None
                self._dimension_field = ""
                self._dimension_numeric = ""
                self._hold_target_after_rotate = True
                self._hold_mouse_region = Vector((event.mouse_region_x, event.mouse_region_y))
                _sync_placement_overlay(self, context, event)
                return {'RUNNING_MODAL'}
        return {'RUNNING_MODAL'}

    def invoke(self, context, event):
        settings = _settings(context)

        try:
            obj = primitives.create_object(
                settings.parametric_part,
                settings.parametric_width,
                settings.parametric_height,
                shape_mode=settings.parametric_shape_mode,
                bias=settings.cyma_bias,
                fullness=settings.parametric_fullness,
                concave_fullness=settings.cyma_concave_fullness,
                convex_fullness=settings.cyma_convex_fullness,
                arc_construction_mode=settings.parametric_arc_construction_mode,
                arc_depth=settings.parametric_arc_depth,
            )
        except Exception as exc:
            self.report({'ERROR'}, f"Could not generate component: {exc}")
            return {'CANCELLED'}
        part_name = settings.parametric_part
        initial_scale = 1.0

        coll = library.ensure_builder_collection(context.scene)
        library.relink_object(obj, coll)
        display_name = obj.get("cpc_primitive_name") or library.display_name(part_name)
        obj.name = f"CPC_Part_{str(display_name).replace(' ', '_').replace('/', '_')}"
        obj["cpc_part"] = True
        obj["cpc_preview"] = True
        obj["cpc_seq"] = _next_seq(context.scene, settings)
        editing_profile_id = str(getattr(settings, "editing_profile_id", "") or "").strip()
        if editing_profile_id:
            obj["cpc_owner_profile_id"] = editing_profile_id
            obj.pop("cpc_build_session_id", None)
        else:
            session_id = _ensure_build_session(context)
            if session_id:
                obj["cpc_build_session_id"] = session_id
            obj.pop("cpc_owner_profile_id", None)
        _ensure_component_id(obj)
        obj.show_in_front = True

        self._obj = obj
        self._initial_part_name = str(part_name)
        self._scale = initial_scale
        self._semantic_size = 1.0
        self._flip_x = False
        self._flip_y = False
        self._rotation_offset = 0.0
        self._auto_align = True
        self._rotate_mode = False
        self._rotate_numeric = ""
        self._dimension_mode = None
        self._dimension_field = ""
        self._dimension_numeric = ""
        self._hold_target_after_rotate = False
        self._hold_mouse_region = None
        self._snap_kind = ""
        self._snap_label = ""
        self.anchor_index = 0

        for other in context.selected_objects:
            other.select_set(False)
        obj.select_set(True)
        context.view_layer.objects.active = obj

        _begin_placement_overlay(self, context, event)
        self._update_preview(context, event)
        context.window_manager.modal_handler_add(self)
        return {'RUNNING_MODAL'}

    def modal(self, context, event):
        if self._dimension_mode:
            return self._dimension_modal(context, event)
        if self._rotate_mode:
            return self._rotation_modal(context, event)

        params = self._placement_parameter_map()
        dimension_keys = placement_parameters.shortcut_text(params)
        dimension_keys = ("  " + dimension_keys.replace(" • ", "  ")) if dimension_keys else ""
        context.workspace.status_text_set(
            ("Place | Click or Enter to adjust handles" if getattr(self,"_component_id","")=="BEZIER_PROFILE" else "Place | Enter Commit")
            + " • Esc Cancel • Tab Anchor • X/Y Flip • Wheel Size • R Rotate"
            f"{dimension_keys} • A Align"
        )

        if event.type == 'MOUSEMOVE':
            if self._hold_target_after_rotate and self._hold_mouse_region is not None:
                mouse = Vector((event.mouse_region_x, event.mouse_region_y))
                if (mouse - self._hold_mouse_region).length <= 8.0:
                    self._orient_preview(context, self._current_target, self._current_outward)
                else:
                    self._hold_target_after_rotate = False
                    self._hold_mouse_region = None
                    self._update_preview(context, event)
            else:
                self._update_preview(context, event)
            context.area.tag_redraw()
            return {'RUNNING_MODAL'}

        if event.type in {'ESC', 'RIGHTMOUSE'} and event.value == 'PRESS':
            self._cleanup(context, remove=True)
            return {'CANCELLED'}

        if event.type in {'LEFTMOUSE', 'RET', 'NUMPAD_ENTER'} and event.value == 'PRESS':
            if not self._obj:
                return {'CANCELLED'}
            self._obj["cpc_preview"] = False
            self._obj["cpc_anchor_index"] = self.anchor_index
            self._obj["cpc_scale"] = self._scale
            self._obj["cpc_flip_x"] = self._flip_x
            self._obj["cpc_flip_y"] = self._flip_y
            self._obj["cpc_rotation_offset"] = self._rotation_offset
            junctions.clear_object(self._obj)
            if self._snap_hit is not None:
                if isinstance(self._snap_hit, dict) and self._snap_hit.get("type") == "HOSTED":
                    junctions.set_hosted_attachment(
                        self._obj,
                        self.anchor_index,
                        self._snap_hit.get("host"),
                        kind=self._snap_hit.get("kind", "MIDPOINT"),
                        fraction=float(self._snap_hit.get("fraction", 0.5)),
                    )
                else:
                    target_obj, target_endpoint = self._snap_hit
                    junctions.connect_endpoints(
                        self._obj,
                        self.anchor_index,
                        target_obj,
                        int(target_endpoint),
                    )
            # Entry is the placement endpoint, not the mutable edit anchor.
            self._obj["cpc_repeat_entry"] = int(self.anchor_index)
            context.workspace.status_text_set(None)
            _clear_placement_overlay(self)
            self._obj = None
            return {'FINISHED'}

        if event.value == 'PRESS':
            if event.type == 'TAB':
                self.anchor_index = 1 - self.anchor_index
                self._refresh_preview(context, event)
                return {'RUNNING_MODAL'}
            if event.type == 'X':
                self._flip_x = not self._flip_x
                self._refresh_preview(context, event)
                return {'RUNNING_MODAL'}
            if event.type == 'Y':
                self._flip_y = not self._flip_y
                self._refresh_preview(context, event)
                return {'RUNNING_MODAL'}
            if event.type == 'A':
                self._auto_align = not self._auto_align
                self._refresh_preview(context, event)
                return {'RUNNING_MODAL'}
            if event.type in placement_parameters.HOTKEY_ORDER:
                if self._begin_dimension_adjust(context, event, event.type):
                    return {'RUNNING_MODAL'}
            if event.type == 'R':
                self._begin_rotation(context, event)
                return {'RUNNING_MODAL'}

        if event.type in {'WHEELUPMOUSE', 'WHEELDOWNMOUSE'} and event.value == 'PRESS':
            factor = 1.02 if event.shift else 1.10
            if event.type == 'WHEELDOWNMOUSE':
                factor = 1.0 / factor
            if self._resize_preview_semantic(context, factor):
                self._refresh_preview(context, event)
            return {'RUNNING_MODAL'}

        return {'RUNNING_MODAL'}


class CPC_OT_PlaceArchitecturalComponent(Operator):
    bl_idname = "cpc.place_architectural_component"
    bl_label = "Place Packed Component"
    bl_description = "Place a packed Constructed Shape or Architectural Component built from connected CPC parts"
    bl_options = {'REGISTER', 'UNDO', 'BLOCKING'}

    _parts = None
    _local_matrices = None
    _instance_id = ""
    _seq_start = 0
    _component_id = ""
    _handle_stage = None
    _arch_params = None

    anchor_index: IntProperty(default=0, min=0, max=1, options={'HIDDEN'})

    # Reuse the proven placement interaction implementation without deriving
    # from a registered RNA Operator class (which is fragile across Blender
    # versions). These are ordinary Python method aliases; this operator has
    # its own Blender RNA identity.
    _mouse_to_builder_plane = CPC_OT_PlacePart._mouse_to_builder_plane
    _nearest_snap = CPC_OT_PlacePart._nearest_snap
    _update_preview = CPC_OT_PlacePart._update_preview
    _refresh_preview = CPC_OT_PlacePart._refresh_preview
    _begin_rotation = CPC_OT_PlacePart._begin_rotation
    _hold_rotation_target = CPC_OT_PlacePart._hold_rotation_target
    _rotation_status = CPC_OT_PlacePart._rotation_status
    _apply_rotation_from_mouse = CPC_OT_PlacePart._apply_rotation_from_mouse
    _apply_numeric_rotation = CPC_OT_PlacePart._apply_numeric_rotation
    _numeric_char = staticmethod(CPC_OT_PlacePart._numeric_char)
    _rotation_modal = CPC_OT_PlacePart._rotation_modal
    _placement_parameter_descriptor = CPC_OT_PlacePart._placement_parameter_descriptor
    _begin_dimension_adjust = CPC_OT_PlacePart._begin_dimension_adjust
    _cycle_dimension_descriptor = CPC_OT_PlacePart._cycle_dimension_descriptor
    _dimension_status = CPC_OT_PlacePart._dimension_status
    _apply_dimension_from_mouse = CPC_OT_PlacePart._apply_dimension_from_mouse
    _dimension_modal = CPC_OT_PlacePart._dimension_modal

    def _cleanup(self, context, remove=True):
        from . import component_handles
        if getattr(component_handles.active,"op",None) is self:
            component_handles.active=None
        self._handle_stage=None
        context.workspace.status_text_set(None)
        _clear_placement_overlay(self)
        if remove:
            for obj in list(self._parts or []):
                if obj and obj.name in bpy.data.objects:
                    _remove_part_object(obj)
        if self._obj and self._obj.name in bpy.data.objects:
            data = self._obj.data if self._obj.type == 'CURVE' else None
            bpy.data.objects.remove(self._obj, do_unlink=True)
            if data and data.users == 0 and data.name in bpy.data.curves:
                bpy.data.curves.remove(data)
        self._obj = None
        self._parts = []
        self._local_matrices = []

    def _orient_preview(self, context, target_world, outward=None):
        # Reuse the proven modal placement math on a non-rendered proxy that
        # represents the complete component's start/end frame.
        CPC_OT_PlacePart._orient_preview(self, context, target_world, outward)
        if not self._obj:
            return
        group_world = self._obj.matrix_world.copy()
        for part, local_m in zip(self._parts or [], self._local_matrices or []):
            part.matrix_world = group_world @ local_m

    def _placement_parameter_map(self):
        return placement_parameters.architectural_parameters(self._component_id, self._arch_params)

    def _get_placement_dimension(self, mode):
        descriptor = self._placement_parameter_descriptor(mode)
        if descriptor is None:
            raise KeyError(mode)
        if descriptor.semantic=="ANGLE":
            return architectural_recipes.extension_angle(self._component_id,self._arch_params,descriptor.field.removesuffix("_angle"))
        if descriptor.field in {"step_tread","step_rise"}:
            return semantic_paths.step_size(self._arch_params)[0 if descriptor.field=="step_tread" else 1]
        return float(self._arch_params.get(descriptor.field, 0.001))

    def _placement_arc_radius(self):
        params = self._placement_parameter_map()
        active_desc = self._placement_parameter_descriptor(getattr(self, "_dimension_mode", None))
        depth_desc = active_desc if active_desc and active_desc.semantic == "ARC_DEPTH" else next((item for item in params if item.semantic == "ARC_DEPTH"), None)
        width_desc = next((item for item in params if item.semantic == "WIDTH_OR_CHORD"), None)
        if depth_desc is None or width_desc is None:
            return None
        try:
            depth = float(self._arch_params.get(depth_desc.field, 0.006))
            if self._component_id in {'CYMA_RECTA_FILLETS', 'CYMA_REVERSA_FILLETS','CYMA_RECTA_PROFILE','CYMA_REVERSA_PROFILE'}:
                orientation = "RECTA" if self._component_id in {'CYMA_RECTA_FILLETS','CYMA_RECTA_PROFILE'} else "REVERSA"
                solution = compound_geometry.solve_cyma_from_primary_depth(
                    float(self._arch_params.get("width", 0.03)),
                    float(self._arch_params.get("height", 0.03)),
                    depth,
                    orientation=orientation,
                )
                return solution.first.radius
            chord_field = depth_desc.chord_field or width_desc.field
            chord = float(self._arch_params.get(chord_field, 0.03))
            return primitive_geometry.arc_radius_from_chord_depth(chord, depth)
        except Exception:
            return None

    def _set_placement_dimension(self, context, mode, value):
        descriptor = self._placement_parameter_descriptor(mode)
        if descriptor is None:
            return
        value = float(value)
        if not math.isfinite(value):
            raise ValueError("Enter a finite dimension")
        baseline = getattr(self, "_packed_dimension_baseline", None)
        if baseline is not None:
            self._arch_params = dict(baseline)
        if descriptor.semantic not in {"SIGNED_LENGTH","ANGLE"}:
            value = max(value,1e-6)
        if descriptor.field == "scotia_p2_y":
            value = max(value, self._arch_params["scotia_p1_y"] + max(self._arch_params["height"]*1e-5,1e-9))
        if descriptor.field == "fillet_b" and self._component_id in architectural_recipes.FILLET_PAIR_COMPONENTS:
            # Selecting J and changing the end length explicitly separates
            # the pair, even if the creation panel had Equal Fillets enabled.
            self._arch_params["equal_fillets"] = False
        if self._component_id in semantic_paths.EXTENSION_IDS:
            if descriptor.field=="fillet_a": self._arch_params["start_enabled"]=True
            if descriptor.field=="fillet_b": self._arch_params["end_enabled"]=True
        if descriptor.semantic=="ANGLE":
            self._arch_params=architectural_recipes.edit_extension_angle(self._component_id,self._arch_params,descriptor.field.removesuffix("_angle"),value)
        else:
            self._arch_params = semantic_paths.edit(self._arch_params,descriptor.field,value) if self._component_id in semantic_paths.IDS else dict(self._arch_params,**{descriptor.field:value})
        self._arch_params = architectural_recipes.normalize_parameters(self._component_id, self._arch_params)
        self._local_matrices = architectural_components.refresh_preview(
            self._obj, self._parts, self._component_id, self._arch_params
        )
        if self._dimension_target is not None:
            self._orient_preview(context, self._dimension_target, self._dimension_outward)

    def _resize_preview_semantic(self, context, factor):
        """Resize the packed recipe parameters, then regenerate its preview."""
        self._arch_params = architectural_recipes.scale_length_parameters(
            self._component_id,
            self._arch_params,
            factor,
        )
        self._local_matrices = architectural_components.refresh_preview(
            self._obj,
            self._parts,
            self._component_id,
            self._arch_params,
        )
        self._semantic_size = max(0.00001, float(self._semantic_size) * float(factor))
        self._scale = 1.0
        if self._current_target is not None:
            self._orient_preview(context, self._current_target, self._current_outward)
        return True

    def invoke(self, context, event):
        settings = _settings(context)
        self._component_id = (
            settings.constructed_shape
            if str(getattr(settings, "construction_kind", "ARCH")) == "CONSTRUCTED"
            else settings.arch_component
        )
        self._packed_dimension_baseline = None
        self._arch_params = architectural_components.scene_parameters(settings, self._component_id)
        try:
            proxy, parts, local_matrices, instance_id = architectural_components.create_preview(
                context, self._component_id, self._arch_params
            )
        except Exception as exc:
            self.report({'ERROR'}, f"Could not generate packed component: {exc}")
            return {'CANCELLED'}

        self._obj = proxy
        self._parts = parts
        self._local_matrices = local_matrices
        self._instance_id = instance_id
        self._seq_start = _next_seq(context.scene, settings)

        editing_profile_id = str(getattr(settings, "editing_profile_id", "") or "").strip()
        session_id = "" if editing_profile_id else _ensure_build_session(context)
        for index, obj in enumerate(parts):
            obj["cpc_seq"] = self._seq_start + index
            if editing_profile_id:
                obj["cpc_owner_profile_id"] = editing_profile_id
                obj.pop("cpc_build_session_id", None)
            else:
                if session_id:
                    obj["cpc_build_session_id"] = session_id
                obj.pop("cpc_owner_profile_id", None)
            _ensure_component_id(obj)

        self._scale = 1.0
        self._semantic_size = 1.0
        self._flip_x = False
        self._flip_y = False
        self._rotation_offset = 0.0
        self._auto_align = True
        self._rotate_mode = False
        self._rotate_numeric = ""
        self._dimension_mode = None
        self._dimension_field = ""
        self._dimension_numeric = ""
        self._hold_target_after_rotate = False
        self._hold_mouse_region = None
        self._snap_hit = None
        self._snap_target = None
        self._snap_kind = ""
        self._snap_label = ""
        self._current_target = None
        self._current_outward = None
        self.anchor_index = 0

        for other in context.selected_objects:
            other.select_set(False)
        if parts:
            parts[0].select_set(True)
            context.view_layer.objects.active = parts[0]

        _begin_placement_overlay(self, context, event)
        self._update_preview(context, event)
        context.window_manager.modal_handler_add(self)
        return {'RUNNING_MODAL'}

    def _finalize(self, context):
        if not self._parts or not self._obj:
            return {'CANCELLED'}
        parts = list(self._parts)
        count = len(parts)

        for obj in parts:
            obj["cpc_preview"] = False
            obj["cpc_scale"] = self._scale
            obj["cpc_flip_x"] = self._flip_x
            obj["cpc_flip_y"] = self._flip_y
            obj["cpc_rotation_offset"] = self._rotation_offset

        # Internal recipe neighbours share End->Start junctions; the placed
        # group anchor joins the snapped target endpoint.
        for obj in parts:
            obj["cpc_anchor_index"] = self.anchor_index
            junctions.clear_object(obj)
        junctions.connect_chain(parts)
        if self._snap_hit is not None:
            group_obj = parts[0] if self.anchor_index == 0 else parts[-1]
            group_endpoint = 0 if self.anchor_index == 0 else 1
            if isinstance(self._snap_hit, dict) and self._snap_hit.get("type") == "HOSTED":
                junctions.set_hosted_attachment(
                    group_obj,
                    group_endpoint,
                    self._snap_hit.get("host"),
                    kind=self._snap_hit.get("kind", "MIDPOINT"),
                    fraction=float(self._snap_hit.get("fraction", 0.5)),
                )
            else:
                target_obj, target_endpoint = self._snap_hit
                junctions.connect_endpoints(
                    group_obj,
                    group_endpoint,
                    target_obj,
                    int(target_endpoint),
                )

        architectural_components.initialise_instance(
            parts, self._component_id, self._arch_params, anchor_index=self.anchor_index
        )
        parts[0]["cpc_repeat_entry"] = int(self.anchor_index)

        # Remove only the non-rendered placement proxy; the recipe children are
        # now normal CPC construction parts.
        proxy = self._obj
        proxy_data = proxy.data if proxy.type == 'CURVE' else None
        bpy.data.objects.remove(proxy, do_unlink=True)
        if proxy_data and proxy_data.users == 0 and proxy_data.name in bpy.data.curves:
            bpy.data.curves.remove(proxy_data)
        self._obj = None
        self._parts = []
        self._local_matrices = []

        for other in context.selected_objects:
            other.select_set(False)
        parts[0].select_set(True)
        context.view_layer.objects.active = parts[0]
        context.workspace.status_text_set(None)
        _clear_placement_overlay(self)
        return {'FINISHED'}

    def modal(self, context, event):
        if self._handle_stage is not None:
            if event.value == 'PRESS' and event.type in {'ESC','RIGHTMOUSE','RET','NUMPAD_ENTER'}:
                stage, self._handle_stage = self._handle_stage, None
                if event.type in {'ESC','RIGHTMOUSE'}:
                    from .component_handles import Session
                    if isinstance(stage,Session):
                        stage.finish(context,True)
                    self._cleanup(context)
                    return {'CANCELLED'}
                try:
                    from .component_handles import Session
                    if isinstance(stage,Session):
                        stage.finish(context,False)
                    else:
                        stage.accept()
                except Exception as exc:
                    self.report({'ERROR'}, str(exc))
                    self._cleanup(context)
                    return {'CANCELLED'}
                return self._finalize(context)
            from .component_handles import Session
            if isinstance(self._handle_stage,Session):
                try:
                    return self._handle_stage.event(context,event)
                except Exception as exc:
                    self.report({'ERROR'},str(exc))
                    self._cleanup(context)
                    return {'CANCELLED'}
            from .bezier_handle_tools import handle_event
            return handle_event(self._handle_stage, context, event)
        if (self._component_id in semantic_paths.IDS and not self._rotate_mode
            and event.value=="PRESS" and not self._dimension_numeric):
            key=event.type
            change=False
            if self._component_id in semantic_paths.EXTENSION_IDS and key in {"U","I"}:
                field="start_enabled" if key=="U" else "end_enabled"
                self._arch_params[field]=not self._arch_params[field]
                change=True
            elif self._component_id=="STEP_PROFILE" and key=="Q" and event.shift:
                self._arch_params["equal_steps"]=not self._arch_params["equal_steps"]
                change=True
            elif self._component_id=="QUIRK_BEAD" and key=="Q" and event.shift:
                self._arch_params["equal_quirks"]=not self._arch_params.get("equal_quirks",False)
                change=True
            elif self._component_id in {"STEP_PROFILE","QUIRK_BEAD"} and key=="M":
                field="nose_mode" if self._component_id=="STEP_PROFILE" else "quirk_mode"
                items=semantic_paths.NOSES if field=="nose_mode" else semantic_paths.QUIRKS
                ids=[item[0] for item in items]
                self._arch_params[field]=ids[(ids.index(self._arch_params[field])+(-1 if event.shift else 1))%len(ids)]
                change=True
            if change:
                self._dimension_mode=None
                self._dimension_field=""
                self._packed_dimension_baseline=None
                self._arch_params=architectural_recipes.normalize_parameters(self._component_id,self._arch_params)
                self._local_matrices=architectural_components.refresh_preview(self._obj,self._parts,self._component_id,self._arch_params)
                if self._current_target is not None:
                    self._orient_preview(context,self._current_target,self._current_outward)
                _sync_placement_overlay(self,context,event)
                return {"RUNNING_MODAL"}
        if (self._component_id in architectural_recipes.DIRECTIONAL_COMPONENTS
            and not self._rotate_mode and event.value == 'PRESS'
            and not self._dimension_numeric and event.type in {'G','B','Q'}):
            if event.type == 'Q' and self._component_id not in architectural_recipes.FILLET_PAIR_COMPONENTS:
                return {'RUNNING_MODAL'}
            # Accept the current mouse-adjusted value before changing direction.
            self._dimension_mode = None
            self._dimension_field = ""
            self._dimension_numeric = ""
            self._packed_dimension_baseline = None
            if event.type == 'Q':
                self._arch_params["equal_fillets"] = not self._arch_params.get("equal_fillets",True)
            else:
                key = "start_direction" if event.type == 'G' else "end_direction"
                if self._component_id in semantic_paths.EXTENSION_IDS:
                    self._arch_params["start_enabled" if event.type=="G" else "end_enabled"]=True
                self._arch_params[key] = architectural_recipes.cycle_extension_direction(
                    self._arch_params.get(key,"TANGENT"), reverse=bool(event.shift))
            self._arch_params = architectural_recipes.normalize_parameters(self._component_id,self._arch_params)
            self._local_matrices = architectural_components.refresh_preview(
                self._obj,self._parts,self._component_id,self._arch_params)
            if self._current_target is not None:
                self._orient_preview(context,self._current_target,self._current_outward)
            self._hold_target_after_rotate = True
            self._hold_mouse_region = Vector((event.mouse_region_x,event.mouse_region_y))
            _sync_placement_overlay(self,context,event)
            context.area.tag_redraw()
            return {'RUNNING_MODAL'}
        if not self._rotate_mode and not self._dimension_mode and event.value == 'PRESS' and event.type in {'LEFTMOUSE', 'RET', 'NUMPAD_ENTER'}:
            if self._component_id == "BEZIER_PROFILE":
                from .bezier_handle_tools import PlacementHandles
                self._handle_stage = PlacementHandles(self, _placement_window_region(context), context.space_data.region_3d)
                context.workspace.status_text_set("Drag handles • Shift Fine • 1/2 Choose overlap • Enter Confirm • Esc Cancel")
                _sync_placement_overlay(self, context, event)
                return {'RUNNING_MODAL'}
            from .component_handles import KINDS, Session
            if (event.type=='LEFTMOUSE' and self._component_id in KINDS and
                    context.scene.cpc_settings.handle_stage):
                self._handle_stage=Session(context,self._parts[0],self)
                context.workspace.status_text_set("Drag handles • Enter Confirm • Esc Cancel")
                viewport_overlay.update_modal(owner=_placement_overlay_owner(self),mode='COMPONENT_EDIT',
                    preview_chains=[],preview_endpoints=[],preview_handles=[],snap_world=None)
                self._handle_stage.preview()
                context.area.tag_redraw()
                return {'RUNNING_MODAL'}
            return self._finalize(context)
        return CPC_OT_PlacePart.modal(self, context, event)


def _repeat_source(context):
    """Use only a successful placement in this active construction session."""
    if getattr(context,"mode","") != 'OBJECT' or not getattr(context,"scene",None):
        return None
    settings = getattr(context.scene,"cpc_settings",None)
    if not settings or viewport_overlay.interaction_active():
        return None
    addon = context.preferences.addons.get(__package__)
    owner = addon.preferences if addon and hasattr(addon.preferences,"ui_tab") else settings
    if owner.ui_tab != 'BUILD':
        return None
    obj = context.object
    if not obj or not obj.get("cpc_parametric") or not junctions.reconnect_eligible(obj):
        return None
    controller = architectural_components.controller_for(obj) if obj.get("cpc_arch_instance_id") else obj
    if not controller or "cpc_repeat_entry" not in controller:
        return None
    parts = architectural_components.instance_parts(controller) if controller.get("cpc_arch_instance_id") else [controller]
    active = _active_builder_parts(context.scene,settings)
    if not parts or any(part not in active or not junctions.reconnect_eligible(part) for part in parts):
        return None
    entry = int(controller["cpc_repeat_entry"])
    if entry not in (0,1):
        return None
    return parts,entry


def _repeat_exit_free(obj, endpoint, all_parts):
    if junctions.hosted_attachment(obj,endpoint):
        return False
    existing = junctions.endpoint_id(obj,endpoint)
    return not existing or not any(
        junctions.endpoint_id(other,index)==existing
        for other in all_parts for index in (0,1)
        if not (other==obj and index==endpoint)
    )


class CPC_OT_RepeatAlongTangent(Operator):
    bl_idname = "cpc.repeat_along_tangent"
    bl_label = "Repeat Along Tangent"
    bl_description = "Append an independent copy of the placed component to its outgoing endpoint, with tangent alignment"
    bl_options = {'REGISTER','UNDO'}

    @classmethod
    def poll(cls,context):
        return bool(context.area and context.area.type=='VIEW_3D' and _repeat_source(context))

    def execute(self,context):
        source = _repeat_source(context)
        if not source:
            return {'CANCELLED'}
        parts,entry = source
        settings = _settings(context)
        exit_index = 1-entry
        entry_obj = parts[0] if entry==0 else parts[-1]
        exit_obj = parts[-1] if entry==0 else parts[0]
        if not _repeat_exit_free(exit_obj,exit_index,_builder_parts(context.scene)):
            self.report({'WARNING'},"Repeat stopped: the outgoing endpoint is already connected")
            return {'CANCELLED'}
        if any(part.parent or len(part.constraints) or len(part.data.splines)!=1 or
               part.data.splines[0].use_cyclic_u for part in parts):
            self.report({'WARNING'},"Repeat requires ordinary open CPC construction parts")
            return {'CANCELLED'}
        old_junction = junctions.endpoint_id(exit_obj,exit_index)
        clones = []
        try:
            # The source's current native curve geometry is the exact placement
            # snapshot. Rigidly transform the complete pack, including mirrors
            # and child transforms, instead of reconstructing from scene defaults.
            start = library.object_endpoint_world(entry_obj,entry)
            end = library.object_endpoint_world(exit_obj,exit_index)
            inward = -library.object_endpoint_outward_world(entry_obj,entry)
            outward = library.object_endpoint_outward_world(exit_obj,exit_index)
            delta = tangent_repeat.continuation_angle(inward,outward)
            transform = Matrix.Translation(end) @ Matrix.Rotation(delta,4,'Z') @ Matrix.Translation(-start)
            tolerance = max(1e-7,float(settings.merge_tolerance))
            if abs((end-start).z)>tolerance:
                raise ValueError("Repeat requires a planar CPC component")
            for left,right in zip(parts,parts[1:]):
                if (library.object_endpoint_world(left,1)-library.object_endpoint_world(right,0)).length>tolerance:
                    raise ValueError("Packed component has disconnected internal endpoints")
            seq = _next_seq(context.scene,settings)
            coll = library.ensure_builder_collection(context.scene)
            instance = f"arch-{uuid.uuid4()}" if parts[0].get("cpc_arch_instance_id") else ""
            for index,part in enumerate(parts):
                clone = part.copy()
                clones.append(clone)
                clone.data = part.data.copy()
                coll.objects.link(clone)
                clone.matrix_world = transform @ part.matrix_world
                clone["cpc_component_id"] = f"cpc-{uuid.uuid4()}"
                clone["cpc_seq"] = seq+index
                clone["cpc_preview"] = False
                clone.pop("cpc_repeat_entry",None)
                if instance:
                    clone["cpc_arch_instance_id"] = instance
                junctions.clear_object(clone)
                _set_part_edit_anchor(clone,entry)
            clones[0]["cpc_repeat_entry"] = entry
            if instance:
                clones[0]["cpc_arch_anchor_index"] = entry
            junctions.connect_chain(clones)
            new_entry = clones[0] if entry==0 else clones[-1]
            if (library.object_endpoint_world(new_entry,entry)-end).length>tolerance:
                raise ValueError("Repeat endpoint alignment failed")
            if (-library.object_endpoint_outward_world(new_entry,entry)).dot(outward)<0.99999:
                raise ValueError("Repeat tangent alignment failed")
            junctions.connect_endpoints(exit_obj,exit_index,new_entry,entry)
        except Exception as exc:
            junctions.set_endpoint_id(exit_obj,exit_index,old_junction)
            for clone in reversed(clones):
                _remove_part_object(clone)
            self.report({'ERROR'},f"Repeat failed: {exc}")
            return {'CANCELLED'}
        for other in list(context.selected_objects):
            other.select_set(False)
        clones[0].select_set(True)
        context.view_layer.objects.active = clones[0]
        viewport_overlay.tag_redraw_all(context)
        return {'FINISHED'}


class CPC_OT_ComponentAssembly(Operator):
    bl_idname = "cpc.component_assembly"
    bl_label = "CPC Component Assembly"
    bl_description = "Duplicate, detach, flip or mirror selected CPC construction components"
    bl_options = {'REGISTER', 'UNDO'}

    action: EnumProperty(items=(
        ('DUPLICATE', "Duplicate Selected", "Independent copy; move with Blender G"),
        ('FLIP_X', "Flip X", "Negate construction X about the active endpoint"),
        ('FLIP_Y', "Flip Y", "Negate construction Y about the active endpoint"),
        ('MIRROR_X', "Mirror X", "Copy selected open chain across the vertical line through its free endpoint"),
        ('MIRROR_Y', "Mirror Y", "Copy selected open chain across the horizontal line through its free endpoint"),
        ('DETACH', "Detach Selected", "Remove only connections to unselected components"),
    ), default='DUPLICATE')

    @classmethod
    def description(cls, context, properties):
        action = properties.action
        if action.startswith("FLIP_"):
            return f"Reflect selected components in {action[-1]} around the active Edit Anchor"
        if action.startswith("MIRROR_"):
            return f"Create a reflected copy in {action[-1]} at the free endpoint of the selected chain"
        if action == "DETACH":
            return "Detach external connections; retain junctions inside the selection"
        return "Create independent copies of selected components; use G to reposition"

    @classmethod
    def poll(cls, context):
        return bool(context.mode == 'OBJECT' and junctions.reconnect_eligible(context.object)
                    and not viewport_overlay.interaction_active())

    def execute(self, context):
        settings = _settings(context)
        try:
            active = context.object
            available = _active_builder_parts(context.scene, settings)
            parts = component_assembly.selection(context.selected_objects, active, available)
            pivot = component_assembly.anchor(active)
            tolerance = max(float(settings.merge_tolerance), 1e-7)
            copies = None
            if self.action == 'DUPLICATE':
                copies = component_assembly.duplicate(context, parts, available)
            elif self.action.startswith('FLIP_'):
                component_assembly.flip(context, parts, pivot, self.action[-1], available)
            elif self.action.startswith('MIRROR_'):
                copies = component_assembly.mirror(context, parts, pivot, self.action[-1], available, tolerance)
            elif self.action == 'DETACH':
                count = component_assembly.detach(parts, available)
                self.report({'INFO'}, f"Detached {count} external connections")
            if copies:
                for obj in list(context.selected_objects):
                    obj.select_set(False)
                for clone in copies.values():
                    clone.select_set(True)
                context.view_layer.objects.active = copies[active]
                if self.action == 'DUPLICATE':
                    self.report({'INFO'}, "Copy selected • G Move")
            viewport_overlay.tag_redraw_all(context)
        except Exception as exc:
            self.report({'WARNING'}, str(exc))
            return {'CANCELLED'}
        return {'FINISHED'}


class CPC_OT_ViewportDimensionEdit(Operator):
    bl_idname = "cpc.viewport_dimension_edit"
    bl_label = "Edit Semantics in Viewport"
    bl_description = "Edit CPC Rotation, Size and dimensions from one semantic viewport surface"
    bl_options = {'REGISTER', 'UNDO'}

    _target = None
    _target_ptr = 0
    _owner = ""
    _window_region = None
    _area_ptr = 0
    _region_ptr = 0
    _active_field = ""
    _input_text = ""
    _pending_field = ""
    _pointer_start_x = 0.0
    _pointer_start_y = 0.0
    _scrub_field = ""
    _scrub_start_value = 0.0
    _scrub_current_value = 0.0
    _scrub_state = None
    _active_state = None

    @classmethod
    def poll(cls, context):
        obj = getattr(context, "object", None)
        return bool(
            context.mode == 'OBJECT'
            and viewport_semantics.target_kind(obj)
        )

    def _mouse_region(self, event):
        region = self._window_region
        if not region:
            return (float(getattr(event, "mouse_region_x", 0.0)), float(getattr(event, "mouse_region_y", 0.0)))
        return (float(event.mouse_x - region.x), float(event.mouse_y - region.y))

    def _target_valid(self, context):
        obj = self._target
        if not obj:
            return False
        try:
            if int(obj.as_pointer()) != self._target_ptr:
                return False
        except Exception:
            return False
        current = getattr(context, "object", None)
        return current is obj and bool(viewport_semantics.target_kind(obj))

    def _set_status(self, context):
        unit_mode = str(getattr(_settings(context), "viewport_unit_mode", "SCENE"))
        context.workspace.status_text_set(
            f"Edit ({unit_mode.title()}) | Drag / type • Shift Fine • Ctrl Snap • Shift+Ctrl Fine Snap • Esc"
        )

    def _clear_pointer_gesture(self):
        self._pending_field = ""
        self._pointer_start_x = 0.0
        self._pointer_start_y = 0.0
        self._scrub_field = ""
        self._scrub_start_value = 0.0
        self._scrub_current_value = 0.0
        self._scrub_state = None

    def _begin_pointer_field(self, field, mouse_region):
        if not field or not field.editable:
            return False
        self._pending_field = str(field.field_id)
        self._pointer_start_x = float(mouse_region[0])
        self._pointer_start_y = float(mouse_region[1])
        self._scrub_field = ""
        viewport_overlay.update_dimension_edit(
            mouse_region=mouse_region,
            hover_field=field.field_id,
            active_field="",
            input_text="",
            scrub_active=False,
            message=f"Drag {field.label} to scrub • Release without dragging to type",
        )
        return True

    def _begin_scrub(self, context, field, mouse_region):
        if not field or not field.editable:
            return False
        try:
            state = viewport_semantics.capture_edit_state(self._target, field.field_id)
        except Exception as exc:
            self._clear_pointer_gesture()
            viewport_overlay.update_dimension_edit(
                mouse_region=mouse_region,
                active_field="",
                scrub_active=False,
                message=f"Error • {exc}",
            )
            return False
        self._pending_field = ""
        self._scrub_field = str(field.field_id)
        self._scrub_state = state
        self._scrub_start_value = float(state["value"])
        self._scrub_current_value = self._scrub_start_value
        shown = viewport_semantics.format_field_value(
            context,
            field,
            value=self._scrub_start_value,
        )
        viewport_overlay.update_dimension_edit(
            mouse_region=mouse_region,
            hover_field="",
            active_field=self._scrub_field,
            input_text=shown,
            scrub_active=True,
            message=f"Scrub {field.label} • Shift fine • Ctrl snap • Esc/RMB cancel",
        )
        return True

    def _apply_scrub_mouse(self, context, event, mouse_region):
        field = viewport_semantics.field_by_id(self._target, self._scrub_field)
        if field is None or not field.editable:
            self._clear_pointer_gesture()
            viewport_overlay.update_dimension_edit(active_field="", scrub_active=False, message="Semantic field is no longer available")
            return False
        mouse_x = float(mouse_region[0])
        total_dx = mouse_x - self._pointer_start_x
        settings = _settings(context)
        try:
            value = viewport_semantics.resolve_scrub_value(
                field.kind,
                self._scrub_start_value,
                total_dx,
                shift=bool(getattr(event, "shift", False)),
                ctrl=bool(getattr(event, "ctrl", False)),
                rotation_snap_radians=math.radians(
                    float(getattr(settings, "rotation_snap_degrees", 15.0))
                ),
            )
            viewport_semantics.apply_edit_value(
                self._target,
                field.field_id,
                value,
                self._scrub_state,
                context,
            )
            self._scrub_current_value = value
        except Exception as exc:
            viewport_overlay.update_dimension_edit(message=f"Error • {exc}")
            return False
        current = viewport_semantics.field_by_id(self._target, field.field_id)
        shown = viewport_semantics.format_field_value(
            context,
            current or field,
            value=value if field.kind == "RESIZE_ACTION" else None,
        )
        viewport_overlay.update_dimension_edit(
            mouse_region=mouse_region,
            active_field=field.field_id,
            input_text=shown,
            scrub_active=True,
            message=f"Scrubbing • {field.label} {shown} • Shift fine • Ctrl snap",
        )
        viewport_overlay.tag_redraw_all(context)
        return True

    def _cancel_scrub(self, context, mouse_region=None):
        field_id = self._scrub_field
        state = self._scrub_state
        field = viewport_semantics.field_by_id(self._target, field_id) if field_id else None
        error = ""
        if field is not None and state:
            try:
                viewport_semantics.restore_edit_state(
                    self._target,
                    field_id,
                    state,
                    context,
                )
            except Exception as exc:
                error = f"Error • {exc}"
        label = field.label if field else "Semantic field"
        self._clear_pointer_gesture()
        viewport_overlay.update_dimension_edit(
            mouse_region=mouse_region, active_field="", hover_field="", input_text="", scrub_active=False,
            message=error or f"Cancelled • {label}",
        )
        viewport_overlay.tag_redraw_all(context)

    def _finish_scrub(self, context, mouse_region=None):
        field = viewport_semantics.field_by_id(self._target, self._scrub_field) if self._scrub_field else None
        label = field.label if field else "Semantic field"
        shown = (
            viewport_semantics.format_field_value(
                context,
                field,
                value=self._scrub_current_value,
            )
            if field
            else ""
        )
        self._clear_pointer_gesture()
        viewport_overlay.update_dimension_edit(
            mouse_region=mouse_region, active_field="", hover_field="", input_text="", scrub_active=False,
            message=f"Applied • {label} {shown}".rstrip(),
        )
        viewport_overlay.tag_redraw_all(context)

    def _activate_field(self, context, field, mouse_region=None):
        if not field or not field.editable:
            return False
        self._clear_pointer_gesture()
        try:
            state = viewport_semantics.capture_edit_state(self._target, field.field_id)
        except Exception as exc:
            viewport_overlay.update_dimension_edit(
                mouse_region=mouse_region,
                active_field="",
                input_text="",
                scrub_active=False,
                message=f"Error • {exc}",
            )
            return False
        self._active_field = str(field.field_id)
        self._active_state = state
        self._input_text = ""
        viewport_overlay.update_dimension_edit(
            mouse_region=mouse_region,
            active_field=self._active_field,
            input_text="",
            scrub_active=False,
            message=f"Type {field.label}",
        )
        return True

    def _cancel_field(self, mouse_region=None):
        self._active_field = ""
        self._active_state = None
        self._input_text = ""
        viewport_overlay.update_dimension_edit(
            mouse_region=mouse_region,
            active_field="",
            input_text="",
            scrub_active=False,
            message="",
        )

    def _commit_field(self, context, mouse_region=None):
        field = viewport_semantics.field_by_id(self._target, self._active_field)
        if field is None:
            self._cancel_field(mouse_region)
            return False
        if not self._input_text.strip():
            viewport_overlay.update_dimension_edit(message=f"Error • Enter a value for {field.label}")
            return False
        try:
            if field.kind in {"LENGTH", "SIGNED_LENGTH"}:
                value = interaction_units.parse_length(
                    context,
                    self._input_text,
                    reference_value=field.value,
                )
            elif field.kind == "ANGLE":
                value = semantic_gestures.parse_angle_degrees(self._input_text)
            elif field.kind in {"FACTOR", "RESIZE_ACTION","COUNT"}:
                value = semantic_gestures.parse_positive_factor(self._input_text)
            else:
                raise ValueError(f"Unsupported semantic field kind: {field.kind}")
            viewport_semantics.apply_edit_value(
                self._target,
                field.field_id,
                value,
                self._active_state,
                context,
            )
        except Exception as exc:
            viewport_overlay.update_dimension_edit(message=f"Error • {exc}")
            return False

        applied = viewport_semantics.field_by_id(self._target, field.field_id)
        shown = viewport_semantics.format_field_value(
            context,
            applied or field,
            value=value if field.kind == "RESIZE_ACTION" else None,
        )
        self._active_field = ""
        self._active_state = None
        self._input_text = ""
        viewport_overlay.update_dimension_edit(
            mouse_region=mouse_region,
            active_field="",
            input_text="",
            scrub_active=False,
            message=f"Applied • {field.label} {shown}",
        )
        viewport_overlay.tag_redraw_all(context)
        return True

    def _finish(self, context):
        if self._scrub_field:
            self._cancel_scrub(context)
        self._clear_pointer_gesture()
        self._active_state = None
        context.workspace.status_text_set(None)
        viewport_overlay.clear_modal(self._owner)
        return {'FINISHED'}

    def invoke(self, context, event):
        # The panel button is a true toggle while an existing viewport-edit
        # session is active.  This avoids stacking modal interaction handlers.
        if viewport_overlay.dimension_edit_active():
            viewport_overlay.clear_modal()
            context.workspace.status_text_set(None)
            return {'FINISHED'}

        obj = context.object
        kind = viewport_semantics.target_kind(obj)
        if not kind:
            return {'CANCELLED'}
        settings = _settings(context)
        if kind == "PROFILE" and getattr(settings, "active_profile", None) is not obj:
            settings.active_profile = obj
        fields = [field for field in viewport_semantics.fields_for(obj) if field.editable]
        if not fields:
            self.report({'INFO'}, "Selected CPC object has no viewport-editable semantics")
            return {'CANCELLED'}

        area = context.area
        if not area or area.type != 'VIEW_3D':
            self.report({'ERROR'}, "Viewport semantic editing requires a 3D View")
            return {'CANCELLED'}
        window_region = next((region for region in area.regions if region.type == 'WINDOW'), None)
        if window_region is None:
            self.report({'ERROR'}, "Could not find the 3D View window region")
            return {'CANCELLED'}

        self._target = obj
        self._target_ptr = int(obj.as_pointer())
        self._owner = f"cpc.viewport_dimension_edit:{id(self)}"
        self._window_region = window_region
        self._area_ptr = int(area.as_pointer())
        self._region_ptr = int(window_region.as_pointer())
        self._active_field = ""
        self._active_state = None
        self._input_text = ""
        self._clear_pointer_gesture()
        mouse_region = self._mouse_region(event)

        viewport_overlay.begin_dimension_edit(
            self._owner,
            obj,
            context,
            mouse_region=mouse_region,
            area_ptr=self._area_ptr,
            region_ptr=self._region_ptr,
        )
        viewport_overlay.update_dimension_edit(message="Drag a semantic value, or click it to type an exact value")
        self._set_status(context)
        context.window_manager.modal_handler_add(self)
        return {'RUNNING_MODAL'}

    def modal(self, context, event):
        if not viewport_overlay.dimension_edit_active():
            context.workspace.status_text_set(None)
            return {'FINISHED'}
        if not self._target_valid(context) or not viewport_overlay.enabled(context):
            return self._finish(context)

        mouse_region = self._mouse_region(event)
        self._set_status(context)

        if self._scrub_field:
            if event.type == 'MOUSEMOVE':
                self._apply_scrub_mouse(context, event, mouse_region)
                return {'RUNNING_MODAL'}
            if event.value == 'PRESS' and event.type in {'ESC', 'RIGHTMOUSE'}:
                self._cancel_scrub(context, mouse_region)
                return {'RUNNING_MODAL'}
            if event.type == 'LEFTMOUSE' and event.value == 'RELEASE':
                self._finish_scrub(context, mouse_region)
                return {'RUNNING_MODAL'}
            return {'RUNNING_MODAL'}

        if self._pending_field:
            if event.type == 'MOUSEMOVE':
                dx = float(mouse_region[0]) - self._pointer_start_x
                if abs(dx) >= 4.0:
                    field = viewport_semantics.field_by_id(self._target, self._pending_field)
                    if self._begin_scrub(context, field, mouse_region):
                        self._apply_scrub_mouse(context, event, mouse_region)
                else:
                    viewport_overlay.update_dimension_edit(mouse_region=mouse_region, hover_field=self._pending_field)
                return {'RUNNING_MODAL'}
            if event.type == 'LEFTMOUSE' and event.value == 'RELEASE':
                field = viewport_semantics.field_by_id(self._target, self._pending_field)
                self._clear_pointer_gesture()
                if field and field.editable:
                    self._activate_field(context, field, mouse_region)
                return {'RUNNING_MODAL'}
            if event.value == 'PRESS' and event.type in {'ESC', 'RIGHTMOUSE'}:
                self._clear_pointer_gesture()
                viewport_overlay.update_dimension_edit(active_field="", hover_field="", scrub_active=False, message="")
                return {'RUNNING_MODAL'}
            return {'RUNNING_MODAL'}

        # Common outer-extension shortcuts are also available in E mode.
        if event.type in {'U','I','G','B','Q'} and event.value=='PRESS' and not self._input_text:
            controller=architectural_components.controller_for(self._target)
            if controller and controller.get("cpc_arch_component_id") in semantic_paths.EXTENSION_IDS:
                try:
                    self._cancel_field(mouse_region)
                    params=architectural_components.controller_parameters(controller)
                    ident=controller.get("cpc_arch_component_id")
                    if event.type=="Q":
                        key=("equal_quirks" if ident=="QUIRK_BEAD" else "equal_steps") if event.shift and ident in {"QUIRK_BEAD","STEP_PROFILE"} else "equal_fillets"
                        params[key]=not params.get(key,False)
                        message=key.replace("_"," ").title()+" • "+("On" if params[key] else "Off")
                    else:
                        side="start" if event.type in {"U","G"} else "end"
                        key=side+"_enabled"
                        if event.type in {"U","I"}:
                            params[key]=not params.get(key,False)
                            message=side.title()+" Extension • "+("On" if params[key] else "Off")
                        else:
                            params[key]=True
                            direction=side+"_direction"
                            params[direction]=architectural_recipes.cycle_extension_direction(params.get(direction,"TANGENT"),reverse=bool(event.shift))
                            message=side.title()+" Direction • "+params[direction]
                    architectural_components.apply_parameters(controller,params,context)
                    viewport_overlay.update_dimension_edit(mouse_region=mouse_region,hover_field="",message=message)
                    viewport_overlay.tag_redraw_all(context)
                except Exception as exc:
                    viewport_overlay.update_dimension_edit(message=f"Error • {exc}")
                return {'RUNNING_MODAL'}

        if self._active_field:
            if event.value == 'PRESS':
                if event.type in {'ESC', 'RIGHTMOUSE'}:
                    self._cancel_field(mouse_region)
                    return {'RUNNING_MODAL'}
                if event.type in {'RET', 'NUMPAD_ENTER'}:
                    self._commit_field(context, mouse_region)
                    return {'RUNNING_MODAL'}
                if event.type == 'BACK_SPACE':
                    self._input_text = self._input_text[:-1]
                    viewport_overlay.update_dimension_edit(
                        mouse_region=mouse_region,
                        input_text=self._input_text,
                        message="",
                    )
                    return {'RUNNING_MODAL'}
                if event.type == 'DEL':
                    self._input_text = ""
                    viewport_overlay.update_dimension_edit(
                        mouse_region=mouse_region,
                        input_text="",
                        message="",
                    )
                    return {'RUNNING_MODAL'}
                if event.type == 'TAB':
                    fields = [f for f in viewport_semantics.fields_for(self._target) if f.editable]
                    if fields:
                        ids = [f.field_id for f in fields]
                        try:
                            idx = ids.index(self._active_field)
                        except ValueError:
                            idx = -1
                        self._cancel_field(mouse_region)
                        self._activate_field(context, fields[(idx + 1) % len(fields)], mouse_region)
                    return {'RUNNING_MODAL'}

                if event.type in placement_parameters.HOTKEY_ORDER and not self._input_text:
                    matches = viewport_semantics.shortcut_fields(self._target, event.type)
                    ids = [item.field_id for item in matches]
                    if matches:
                        if self._active_field in ids:
                            next_field = matches[(ids.index(self._active_field)+1)%len(matches)]
                        else:
                            next_field = matches[0]
                        self._cancel_field(mouse_region)
                        self._activate_field(context, next_field, mouse_region)
                        return {'RUNNING_MODAL'}

                char = str(getattr(event, "unicode", "") or "")
                if char and char in "0123456789.+-/ '\"mMcC":
                    self._input_text += char
                    viewport_overlay.update_dimension_edit(
                        mouse_region=mouse_region,
                        input_text=self._input_text,
                        message="",
                    )
                    return {'RUNNING_MODAL'}

            # While entering a dimension, consume ordinary keyboard/mouse
            # events so Blender does not start unrelated transforms.  View
            # navigation remains available through middle mouse / wheel / NDOF.
            if event.type in {'MIDDLEMOUSE', 'WHEELUPMOUSE', 'WHEELDOWNMOUSE', 'NDOF_MOTION'}:
                return {'PASS_THROUGH'}
            if event.type == 'MOUSEMOVE':
                viewport_overlay.update_dimension_edit(mouse_region=mouse_region)
            return {'RUNNING_MODAL'}

        if event.type == 'MOUSEMOVE':
            hover = viewport_overlay.hit_test_dimension(
                context,
                mouse_region[0],
                mouse_region[1],
                area_ptr=self._area_ptr,
                region_ptr=self._region_ptr,
            )
            if hover != viewport_overlay.hovered_dimension():
                viewport_overlay.update_dimension_edit(
                    mouse_region=mouse_region,
                    hover_field=hover,
                )
            # Keep Blender's own hover handling outside the CPC HUD only.
            if viewport_overlay.hit_test_hud(*mouse_region,area_ptr=self._area_ptr,region_ptr=self._region_ptr):
                return {'RUNNING_MODAL'}
            return {'PASS_THROUGH'}

        if event.value == 'PRESS':
            if event.type in {'ESC', 'RIGHTMOUSE'}:
                return self._finish(context)

            if (
                event.type == 'TAB'
                and viewport_semantics.target_kind(self._target) == "COMPONENT"
            ):
                current = 1 if int(self._target.get("cpc_anchor_index", 0)) else 0
                _set_part_edit_anchor(self._target, 1 - current)
                anchor_name = "End" if int(self._target.get("cpc_anchor_index", 0)) else "Start"
                viewport_overlay.update_dimension_edit(
                    mouse_region=mouse_region,
                    hover_field="",
                    message=f"Edit Anchor • {anchor_name} fixed",
                )
                viewport_overlay.tag_redraw_all(context)
                return {'RUNNING_MODAL'}

            if event.type == 'LEFTMOUSE':
                hit = viewport_overlay.hit_test_dimension(
                    context,
                    mouse_region[0],
                    mouse_region[1],
                    area_ptr=self._area_ptr,
                    region_ptr=self._region_ptr,
                )
                if hit=="component_handles":
                    self._finish(context)
                    bpy.ops.cpc.component_handles('INVOKE_DEFAULT')
                    return {'FINISHED'}
                field = viewport_semantics.field_by_id(self._target, hit) if hit else None
                if field and field.editable:
                    self._begin_pointer_field(field, mouse_region)
                    return {'RUNNING_MODAL'}
                if viewport_overlay.hit_test_hud(*mouse_region,area_ptr=self._area_ptr,region_ptr=self._region_ptr):
                    return {'RUNNING_MODAL'}
                return {'PASS_THROUGH'}

            if event.type in placement_parameters.HOTKEY_ORDER:
                field = viewport_semantics.shortcut_field(self._target, event.type)
                if field:
                    self._activate_field(context, field, mouse_region)
                    return {'RUNNING_MODAL'}

        return {'PASS_THROUGH'}


class CPC_OT_SetEditAnchor(Operator):
    bl_idname = "cpc.set_edit_anchor"
    bl_label = "Set Edit Anchor"
    bl_description = "Choose the fixed endpoint for semantic edits and the assembly Flip/Mirror pivot"
    bl_options = {'REGISTER', 'UNDO'}

    anchor: IntProperty(name="Anchor", default=0, min=0, max=1, options={'HIDDEN'})

    @classmethod
    def poll(cls, context):
        obj = context.object
        return bool(
            obj and obj.type == 'CURVE' and obj.get("cpc_part")
            and (obj.get("cpc_parametric") or obj.get("cpc_custom_bezier")) and not obj.get("cpc_preview")
        )

    def execute(self, context):
        obj = context.object
        if not obj:
            return {'CANCELLED'}
        _set_part_edit_anchor(obj, self.anchor)
        try:
            viewport_overlay.tag_redraw_all(context)
        except Exception:
            pass
        return {'FINISHED'}


class CPC_OT_AdjustPartRotation(Operator):
    bl_idname = "cpc.adjust_part_rotation"
    bl_label = "Adjust Part Rotation"
    bl_description = "Rotate the selected CPC part around its chosen Edit Anchor; the opposite junction side follows"
    bl_options = {'REGISTER', 'UNDO'}

    action: EnumProperty(
        name="Action",
        items=(
            ('NEGATIVE', "Negative", "Rotate by the negative CPC rotation-snap increment"),
            ('RESET', "Reset", "Return this CPC part rotation offset to zero"),
            ('POSITIVE', "Positive", "Rotate by the positive CPC rotation-snap increment"),
        ),
        default='POSITIVE',
        options={'HIDDEN'},
    )

    @classmethod
    def poll(cls, context):
        obj = context.object
        return bool(
            obj and obj.type == 'CURVE' and obj.get("cpc_part")
            and obj.get("cpc_parametric") and not obj.get("cpc_preview")
        )

    def execute(self, context):
        obj = context.object
        if not obj:
            return {'CANCELLED'}
        if self.action == 'RESET':
            obj.cpc_part_rotation = 0.0
        else:
            step = math.radians(max(1.0, float(_settings(context).rotation_snap_degrees)))
            obj.cpc_part_rotation += -step if self.action == 'NEGATIVE' else step
        return {'FINISHED'}


class CPC_OT_ReconnectTouchingEndpoints(Operator):
    bl_idname = "cpc.reconnect_touching_endpoints"
    bl_label = "Reconnect Touching Endpoints"
    bl_description = "Rebuild CPC endpoint junctions for physically touching parts without moving geometry"
    bl_options = {'REGISTER', 'UNDO'}

    @classmethod
    def poll(cls, context):
        return len(_reconnect_candidates(context)) >= 2

    def execute(self, context):
        settings = _settings(context)
        candidates = _reconnect_candidates(context)
        if len(candidates) < 2:
            self.report({'INFO'}, "Select at least two eligible CPC parts")
            return {'CANCELLED'}
        try:
            stats = junctions.reconnect_touching_endpoints(
                candidates,
                float(settings.merge_tolerance),
            )
        except (TypeError, ValueError) as exc:
            self.report({'ERROR'}, str(exc))
            return {'CANCELLED'}
        if not stats.clusters:
            self.report({'INFO'}, "No touching CPC endpoints found")
            return {'CANCELLED'}
        self.report(
            {'INFO'},
            f"Reconnected {stats.endpoints} endpoints in {stats.clusters} junctions "
            f"({stats.new_ids} new, {stats.merged_ids} merged)",
        )
        return {'FINISHED'}



class CPC_OT_DrawProfile(Operator):
    bl_idname = "cpc.draw_profile"
    bl_label = "Draw Profile"
    bl_description = "Draw one native Bezier profile from continuous lines, tangent arcs and dragged Bézier handles"
    bl_options = {'REGISTER', 'UNDO'}

    _obj = None
    _nearest_snap = CPC_OT_PlacePart._nearest_snap
    _OWNER = "DRAW_PROFILE"

    @classmethod
    def poll(cls, context):
        return (getattr(context,"mode","") == 'OBJECT'
                and getattr(context,"area",None) is not None
                and context.area.type == 'VIEW_3D'
                and not viewport_overlay.interaction_active())

    def invoke(self, context, event):
        region = next((r for r in context.area.regions if r.type == 'WINDOW'),None)
        if region is None or context.space_data.region_3d is None:
            self.report({'ERROR'}, "A 3D viewport window is required")
            return {'CANCELLED'}
        self._area_ptr = context.area.as_pointer()
        self._region_ptr = region.as_pointer()
        self._origin = context.scene.cursor.location.copy()
        self._start = None
        self._start_hit = None
        self._start_tangent = None
        self._start_handle = None
        self._pending_handle = None
        self._drag = None
        self._raw_target = None
        self._history = []
        self._mode = 'LINE'
        self._axis = ''
        self._typed = ''
        self._candidate = None
        self._candidate_hit = None
        self._target = None
        self._error = ''
        self._obj = None
        viewport_overlay.begin_modal(self._OWNER,title="Draw Profile",mode="DRAW",
                                     area_ptr=self._area_ptr,region_ptr=self._region_ptr)
        self._hud(context)
        context.workspace.status_text_set("Draw Profile | Click start • L Line • A Arc • B Bézier • Enter Finish • Esc Cancel")
        context.window_manager.modal_handler_add(self)
        return {'RUNNING_MODAL'}

    def _spans(self):
        return tuple(seg for spans, _, _ in self._history for seg in spans)

    def _end(self):
        return self._history[-1][0][-1].p1 if self._history else self._start

    def _tangent(self):
        return draw_geometry.end_tangent(self._history[-1][0]) if self._history else self._start_tangent

    def _outgoing_handle(self):
        return self._history[-1][2] if self._history else self._start_handle

    def _aligned_indices(self):
        result = [0] if self._start_handle is not None else []
        index = 0
        for spans, _, handle in self._history:
            index += len(spans)
            if handle is not None:
                result.append(index)
        return result

    def _world(self, p):
        return (p[0],p[1],self._origin.z)

    def _region(self,context):
        if context.area is None or context.area.as_pointer() != self._area_ptr:
            return None
        return next((r for r in context.area.regions if r.as_pointer() == self._region_ptr),None)

    def _snap_allowed(self,context,hit,kind):
        if kind != 'ENDPOINT' or hit is None:
            return True
        obj, index = hit
        if junctions.hosted_attachment(obj,index):
            return False
        jid = junctions.endpoint_id(obj,index)
        if not jid:
            return True
        # Do not silently create a branch or clear a hosted relation.
        return not any(junctions.endpoint_id(other,k) == jid
                       for other in _active_builder_parts(context.scene,_settings(context))
                       for k in (0,1) if other != obj or k != index)

    def _hud(self,context,snap=None):
        spans = self._spans()
        if self._candidate:
            spans += self._candidate
        chain = [self._world(p) for p in draw_geometry.sample(spans)] if spans else []
        ends = []
        if self._start is not None:
            target = self._target or self._end()
            ends = [self._world(self._start),self._world(target)]
        handles = []
        if self._mode == 'BEZIER':
            if self._start is not None and self._outgoing_handle() is not None:
                anchor, handle = self._end(), self._outgoing_handle()
                handles.append(tuple(self._world((anchor[0]+sign*handle[0],anchor[1]+sign*handle[1]))
                                     for sign in (-1,0,1)))
            if self._target is not None and self._pending_handle is not None:
                anchor, handle = self._target, self._pending_handle
                handles.append(tuple(self._world((anchor[0]+sign*handle[0],anchor[1]+sign*handle[1]))
                                     for sign in (-1,0,1)))
        if self._start is None and self._target is not None:
            ends = [self._world(self._target)]
        lines = ["Click start point" if self._start is None else
                 f"{'Bézier' if self._mode == 'BEZIER' else self._mode.title()} • {len(self._history)} span(s)"]
        if self._axis:
            lines.append(f"Axis: {self._axis}")
        if self._start is not None and self._target is not None:
            chord = math.hypot(self._target[0]-self._end()[0],self._target[1]-self._end()[1])
            lines.append("Chord: "+interaction_units.format_length(context,chord))
        if self._typed:
            lines.append("Typed chord: "+self._typed)
        if self._error:
            lines.append(self._error)
        lines += ["L Line • A Arc • B Bézier • X/Y Axis",
                  "Click corner • Drag handles" if self._mode == 'BEZIER' else "Click point",
                  "Enter Finish • Backspace Undo • Esc Cancel",
                  "Type chord + Enter"]
        viewport_overlay.update_modal(owner=self._OWNER,mode="DRAW",lines=lines,
            snap_kind=snap[5] if snap else "",snap_label=snap[6] if snap else "",
            snap_world=snap[2] if snap else None,preview_chains=[chain] if chain else [],
            preview_endpoints=ends,preview_handles=handles,anchor_index=1)

    def _pointer_world(self,context,event,region):
        coord = Vector((event.mouse_x-region.x,event.mouse_y-region.y))
        rv3d = context.space_data.region_3d
        ray = view3d_utils.region_2d_to_origin_3d(region,rv3d,coord)
        direction = view3d_utils.region_2d_to_vector_3d(region,rv3d,coord)
        if abs(direction.z) < 1e-8:
            return None
        free = ray+direction*((self._origin.z-ray.z)/direction.z)
        free.z = self._origin.z
        return free

    def _update(self,context,event,region):
        self._candidate = None
        self._candidate_hit = None
        self._pending_handle = None
        self._error = ''
        coord = Vector((event.mouse_x-region.x,event.mouse_y-region.y))
        free = self._pointer_world(context,event,region)
        self._raw_target = free.copy() if free is not None else None
        if free is None:
            self._target = None
            self._error = "Use Top view or a non-edge-on drawing view"
            self._hud(context)
            return
        snap = self._nearest_snap(context,event,region=region,mouse2d=coord,
                                  origin=self._origin,free_target=free,
                                  plane_tolerance=1e-7,
                                  candidate_filter=lambda hit,kind:self._snap_allowed(context,hit,kind))
        world = snap[2].copy() if snap else free.copy()
        hit = snap[4] if snap else None
        self._target = (world.x,world.y)
        if self._start is None:
            self._candidate_hit = hit
            self._start_direction = tuple(snap[3][:2]) if snap and snap[3] is not None else None
            self._hud(context,snap)
            return
        end = self._end()
        # Explicit axis and typed chord are higher priority than semantic snaps.
        if self._axis or self._typed:
            if self._typed:
                world = free.copy()
            if self._axis == 'X':
                world.y = end[1]
            elif self._axis == 'Y':
                world.x = end[0]
            if self._typed or (snap and (world-snap[2]).length > 1e-8):
                hit,snap = None,None
        if self._typed:
            try:
                dx,dy = world.x-end[0],world.y-end[1]
                n = math.hypot(dx,dy)
                if n <= 1e-9:
                    raise ValueError("Move mouse to choose chord direction")
                length = interaction_units.parse_length(context,self._typed,reference_value=n)
                if not math.isfinite(length) or length <= 1e-9:
                    raise ValueError("Chord length must be positive")
                world.x,world.y = end[0]+dx*length/n,end[1]+dy*length/n
            except (ValueError,OverflowError) as exc:
                self._error = str(exc)
                self._target = (world.x,world.y)
                self._hud(context)
                return
        self._target = (world.x,world.y)
        if math.hypot(self._target[0]-self._start[0],self._target[1]-self._start[1]) <= 1e-9:
            self._error = "Closed profiles are deferred; choose another endpoint"
            self._hud(context)
            return
        try:
            if self._mode == 'ARC':
                tangent = self._tangent()
                if tangent is None:
                    raise ValueError("Draw a line first or start from a tangent snap")
                self._candidate = draw_geometry.tangent_arc_span(end,tangent,self._target)
            elif self._mode == 'BEZIER':
                self._candidate = draw_geometry.bezier_span(end,self._target,start_handle=self._outgoing_handle())
            else:
                self._candidate = draw_geometry.line_span(end,self._target)
            self._candidate_hit = hit
        except ValueError as exc:
            self._error = str(exc)
        self._hud(context,snap)

    def _begin_bezier_drag(self,event):
        if self._target is None or self._raw_target is None or (self._start is not None and not self._candidate):
            return False
        # Freeze the snapped endpoint; handle length is relative to raw mouse
        # displacement, so snapping never creates a spurious tangent.
        self._drag = ((event.mouse_x,event.mouse_y),self._raw_target.copy())
        return True

    def _update_bezier_drag(self,context,event,region):
        pixels, raw_start = self._drag
        free = self._pointer_world(context,event,region)
        if free is None:
            return
        delta = free-raw_start
        moved = math.hypot(event.mouse_x-pixels[0],event.mouse_y-pixels[1])
        self._pending_handle = (delta.x,delta.y) if moved >= 4 and math.hypot(delta.x,delta.y)>1e-9 else None
        if self._start is not None:
            self._candidate = draw_geometry.bezier_span(self._end(),self._target,
                start_handle=self._outgoing_handle(),end_handle=self._pending_handle)
        self._hud(context)

    def _finish_bezier_drag(self,context,event,region):
        self._update_bezier_drag(context,event,region)
        self._drag = None
        return self._accept(context)

    def _accept(self,context):
        if self._start is None:
            if self._target is None:
                return False
            self._start = self._target
            self._start_hit = self._candidate_hit
            self._start_handle = self._pending_handle if self._mode == 'BEZIER' else None
            self._start_tangent = self._start_handle or getattr(self,"_start_direction",None)
        elif self._candidate:
            self._history.append((self._candidate,self._candidate_hit,
                                  self._pending_handle if self._mode == 'BEZIER' else None))
        else:
            return False
        self._candidate = None
        self._candidate_hit = None
        self._typed = ''
        self._pending_handle = None
        self._error = ''
        self._hud(context)
        return True

    def _cleanup(self,context):
        viewport_overlay.clear_modal(self._OWNER)
        context.workspace.status_text_set(None)

    def cancel(self,context):
        self._cleanup(context)

    def _finish(self,context):
        if not self._history:
            self._error = "Draw at least one span before Finish"
            self._hud(context)
            return {'RUNNING_MODAL'}
        settings = _settings(context)
        end_hit = self._history[-1][1]
        parts = _active_builder_parts(context.scene,settings)
        # Validate attachments again; no scene writes before this check.
        for hit in (self._start_hit,end_hit):
            if hit is None:
                continue
            host = hit.get("host") if isinstance(hit,dict) else hit[0]
            if host not in parts:
                self._error = "Snap target is no longer in the active construction"
                self._hud(context)
                return {'RUNNING_MODAL'}
            if not isinstance(hit,dict) and not self._snap_allowed(context,hit,"ENDPOINT"):
                self._error = "Snap endpoint is already connected"
                self._hud(context)
                return {'RUNNING_MODAL'}
        try:
            spec = draw_geometry.bezier_spec(self._spans(),aligned_indices=self._aligned_indices())
            seq = _next_seq(context.scene,settings)
            coll = library.ensure_builder_collection(context.scene)
            obj = geometry.create_custom_bezier_part("CPC_Drawn_Profile",spec,coll)
        except Exception as exc:
            self.report({'ERROR'},str(exc))
            self._cleanup(context)
            return {'CANCELLED'}
        obj.matrix_world = Matrix.Translation(Vector(self._world(self._start)))
        obj["cpc_part"] = True
        obj["cpc_custom_bezier"] = True
        obj["cpc_preview"] = False
        obj["cpc_seq"] = seq
        obj["cpc_anchor_index"] = 0
        obj["cpc_primitive_id"] = ""
        obj["cpc_primitive_name"] = "Custom Bézier"
        _ensure_component_id(obj)
        editing_id = str(getattr(settings,"editing_profile_id","") or "").strip()
        if editing_id:
            obj["cpc_owner_profile_id"] = editing_id
        else:
            obj["cpc_build_session_id"] = _ensure_build_session(context)
        obj.show_in_front = True
        obj.hide_set(False)
        obj.hide_render = False
        for index, hit in enumerate((self._start_hit,end_hit)):
            if isinstance(hit,dict):
                junctions.set_hosted_attachment(obj,index,hit["host"],
                    kind=hit.get("kind","MIDPOINT"),fraction=hit.get("fraction",0.5))
            elif hit is not None:
                junctions.connect_endpoints(obj,index,hit[0],hit[1],objects=parts+[obj])
        connected_transforms.sync_object(obj)
        for other in tuple(context.selected_objects):
            other.select_set(False)
        obj.select_set(True)
        context.view_layer.objects.active = obj
        self._cleanup(context)
        self.report({'INFO'}, "Created one editable CPC Bézier component")
        return {'FINISHED'}

    def modal(self,context,event):
        if event.type == 'WINDOW_DEACTIVATE' or (event.type in {'ESC','RIGHTMOUSE'} and event.value == 'PRESS'):
            self._cleanup(context)
            return {'CANCELLED'}
        region = self._region(context)
        if region is None:
            return {'PASS_THROUGH'}
        x,y = event.mouse_x-region.x,event.mouse_y-region.y
        inside = 0 <= x < region.width and 0 <= y < region.height
        if self._drag is not None:
            if event.type in {'MOUSEMOVE','INBETWEEN_MOUSEMOVE'}:
                self._update_bezier_drag(context,event,region)
            elif event.type == 'LEFTMOUSE' and event.value == 'RELEASE':
                self._finish_bezier_drag(context,event,region)
            return {'RUNNING_MODAL'}
        if event.type in {'MIDDLEMOUSE','WHEELUPMOUSE','WHEELDOWNMOUSE','TRACKPADPAN','TRACKPADZOOM'}:
            return {'PASS_THROUGH'}
        if event.type == 'MOUSEMOVE':
            if inside:
                self._update(context,event,region)
            return {'RUNNING_MODAL'}
        if event.value != 'PRESS':
            return {'RUNNING_MODAL'}
        if event.type in {'RET','NUMPAD_ENTER'}:
            if self._typed:
                if inside:
                    self._update(context,event,region)
                    self._accept(context)
                return {'RUNNING_MODAL'}
            return self._finish(context)
        if event.type == 'LEFTMOUSE':
            if inside and not viewport_overlay.hit_test_hud(x,y,area_ptr=self._area_ptr,region_ptr=self._region_ptr):
                # Ignore click on overlapping N-panel/toolbar, not just region bounds.
                if not any(r.type in {'UI','TOOLS','HEADER','TOOL_HEADER'} and
                           r.width > 1 and r.height > 1 and
                           r.x <= event.mouse_x < r.x+r.width and
                           r.y <= event.mouse_y < r.y+r.height for r in context.area.regions):
                    self._update(context,event,region)
                    if self._mode == 'BEZIER':
                        self._begin_bezier_drag(event)
                    else:
                        self._accept(context)
            return {'RUNNING_MODAL'}
        if event.type == 'BACK_SPACE':
            if self._typed:
                self._typed = self._typed[:-1]
            elif self._history:
                self._history.pop()
            else:
                self._start = self._start_hit = self._start_tangent = self._start_handle = None
            self._candidate = None
            self._target = None
            if inside:
                self._update(context,event,region)
            else:
                self._hud(context)
            return {'RUNNING_MODAL'}
        if event.type in {'L','A','B','X','Y','C'} and not self._typed:
            if event.type == 'L':
                self._mode = 'LINE'
            elif event.type == 'A':
                if self._start is None or self._tangent() is None:
                    self._error = "First draw a line or snap to an existing tangent"
                    self._hud(context)
                    return {'RUNNING_MODAL'}
                self._mode = 'ARC'
            elif event.type == 'B':
                self._mode = 'BEZIER'
            elif event.type in {'X','Y'}:
                self._axis = '' if self._axis == event.type else event.type
            else:
                self._error = "Close is deferred until cyclic persistence is supported"
                self._hud(context)
                return {'RUNNING_MODAL'}
            if inside:
                self._update(context,event,region)
            return {'RUNNING_MODAL'}
        char = getattr(event,"unicode","") or ""
        if self._start is not None and char and len(char) == 1 and char in ("0123456789.+-/ mMcCiInNftFT" + chr(39) + chr(34)):
            self._typed += char
            if inside:
                self._update(context,event,region)
            return {'RUNNING_MODAL'}
        return {'RUNNING_MODAL'}


class CPC_OT_AddCustomBezier(Operator):
    bl_idname = "cpc.add_custom_bezier"
    bl_label = "Add Custom Bézier"
    bl_description = "Create a native two-point Bézier from the selected CPC part's continuation endpoint"
    bl_options = {'REGISTER', 'UNDO'}

    @classmethod
    def poll(cls, context):
        obj = getattr(context, "object", None)
        return bool(
            getattr(context, "mode", "OBJECT") == 'OBJECT'
            and obj
            and obj.type == 'CURVE'
            and obj.get("cpc_part")
            and not obj.get("cpc_preview")
            and not obj.get("cpc_profile")
        )

    def execute(self, context):
        settings = _settings(context)
        source = getattr(context, "object", None)
        if not source:
            return {'CANCELLED'}

        parts = _active_builder_parts(context.scene, settings)
        if source not in parts:
            self.report({'ERROR'}, "Selected CPC part is not in the active construction")
            return {'CANCELLED'}

        # The Edit Anchor is the fixed/back side of a construction component.
        # Continue from the opposite endpoint so reversing the Edit Anchor also
        # reverses which side receives the new freeform section.
        source_anchor = 1 if int(source.get("cpc_anchor_index", 0)) else 0
        source_endpoint = 1 - source_anchor

        # Do not silently introduce a branch into the endpoint graph.
        if junctions.hosted_attachment(source, source_endpoint):
            self.report({'ERROR'}, "Selected continuation endpoint is already attached")
            return {'CANCELLED'}

        junction_id = junctions.endpoint_id(source, source_endpoint)
        if junction_id:
            for other in parts:
                if other == source:
                    continue
                if any(junctions.endpoint_id(other, endpoint) == junction_id for endpoint in (0, 1)):
                    self.report(
                        {'ERROR'},
                        "Selected continuation endpoint is already connected; choose the opposite Edit Anchor or remove the downstream part",
                    )
                    return {'CANCELLED'}

        start_world = library.object_endpoint_world(source, source_endpoint)
        tangent_world = library.object_endpoint_outward_world(source, source_endpoint)

        # Scale the starter segment from the selected component rather than
        # imposing a fixed modelling-unit length.  The user immediately enters
        # native Edit Mode and can move/extrude P1 normally.
        source_span = (
            library.object_endpoint_world(source, 1)
            - library.object_endpoint_world(source, 0)
        ).length
        initial_length = max(source_span * 0.5, float(settings.merge_tolerance) * 20.0, 0.001)

        coll = library.ensure_builder_collection(context.scene)
        try:
            obj = geometry.create_aligned_custom_bezier_seed(
                "CPC_Custom_Bezier",
                start_world,
                tangent_world,
                initial_length,
                coll,
            )
        except Exception as exc:
            self.report({'ERROR'}, str(exc))
            return {'CANCELLED'}

        obj["cpc_part"] = True
        obj["cpc_custom_bezier"] = True
        obj["cpc_preview"] = False
        obj["cpc_seq"] = _next_seq(context.scene, settings)
        obj["cpc_anchor_index"] = 0
        obj["cpc_primitive_id"] = ""
        obj["cpc_primitive_name"] = "Custom Bézier"
        _ensure_component_id(obj)

        editing_profile_id = str(getattr(settings, "editing_profile_id", "") or "").strip()
        if editing_profile_id:
            obj["cpc_owner_profile_id"] = editing_profile_id
            obj.pop("cpc_build_session_id", None)
        else:
            session_id = _ensure_build_session(context)
            obj["cpc_build_session_id"] = session_id
            obj.pop("cpc_owner_profile_id", None)

        obj.show_in_front = True
        obj.hide_set(False)
        obj.hide_render = False

        parts = _active_builder_parts(context.scene, settings)
        junctions.connect_endpoints(
            source,
            source_endpoint,
            obj,
            0,
            objects=parts,
        )
        connected_transforms.sync_object(obj)

        # Hand the newly created section straight to Blender's native curve
        # editor with P1 selected.  P0 remains the CPC attachment/local origin.
        try:
            for selected in tuple(getattr(context, "selected_objects", ()) or ()):
                selected.select_set(False)
            obj.select_set(True)
            context.view_layer.objects.active = obj

            spline = obj.data.splines[0]
            for bp in spline.bezier_points:
                bp.select_control_point = False
                bp.select_left_handle = False
                bp.select_right_handle = False
            end_point = spline.bezier_points[-1]
            end_point.select_control_point = True
            end_point.select_left_handle = True
            end_point.select_right_handle = True
            bpy.ops.object.mode_set(mode='EDIT')
        except Exception:
            # Creation/connectivity is still valid even when a non-3D-view
            # context prevents automatic Edit Mode entry.
            pass

        self.report(
            {'INFO'},
            "Created tangent-aligned Custom Bézier with two ALIGNED control points",
        )
        return {'FINISHED'}


class CPC_OT_AdoptBezierPart(Operator):
    bl_idname = "cpc.adopt_bezier_part"
    bl_label = "Adopt Selected Bézier"
    bl_description = "Adopt the selected native Blender Bézier curve as a CPC custom construction section"
    bl_options = {'REGISTER', 'UNDO'}

    @classmethod
    def poll(cls, context):
        obj = getattr(context, "object", None)
        return bool(
            obj
            and obj.type == 'CURVE'
            and not obj.get("cpc_part")
            and not obj.get("cpc_profile")
            and not obj.get("cpc_preview")
        )

    def execute(self, context):
        settings = _settings(context)
        obj = getattr(context, "object", None)
        if not obj:
            return {'CANCELLED'}

        try:
            geometry.rebase_custom_bezier_to_start(obj)
        except Exception as exc:
            self.report({'ERROR'}, str(exc))
            return {'CANCELLED'}

        coll = library.ensure_builder_collection(context.scene)
        library.relink_object(obj, coll)

        obj["cpc_part"] = True
        obj["cpc_custom_bezier"] = True
        obj["cpc_preview"] = False
        obj["cpc_seq"] = _next_seq(context.scene, settings)
        obj["cpc_anchor_index"] = 0
        obj["cpc_primitive_id"] = ""
        obj["cpc_primitive_name"] = "Custom Bézier"
        _ensure_component_id(obj)

        editing_profile_id = str(getattr(settings, "editing_profile_id", "") or "").strip()
        if editing_profile_id:
            obj["cpc_owner_profile_id"] = editing_profile_id
            obj.pop("cpc_build_session_id", None)
        else:
            session_id = _ensure_build_session(context)
            obj["cpc_build_session_id"] = session_id
            obj.pop("cpc_owner_profile_id", None)

        obj.show_in_front = True
        obj.hide_set(False)
        obj.hide_render = False

        # Adoption is an explicit semantic action, but only the adopted
        # section's own endpoints are eligible for automatic connection here.
        # Unrelated touching CPC parts are left alone.
        parts = _active_builder_parts(context.scene, settings)
        tolerance = max(float(settings.merge_tolerance), 1.0e-6)
        connected_count = 0
        others = [part for part in parts if part != obj]
        for custom_endpoint in (0, 1):
            custom_world = library.object_endpoint_world(obj, custom_endpoint)
            best = None
            for other in others:
                for other_endpoint in (0, 1):
                    other_world = library.object_endpoint_world(other, other_endpoint)
                    distance = (custom_world - other_world).length
                    if best is None or distance < best[0]:
                        best = (distance, other, other_endpoint)
            if best and best[0] <= tolerance:
                junctions.connect_endpoints(
                    obj,
                    custom_endpoint,
                    best[1],
                    best[2],
                    objects=parts,
                )
                connected_count += 1

        connected_transforms.sync_object(obj)
        if connected_count:
            self.report(
                {'INFO'},
                f"Adopted native Bézier '{obj.name}' and connected {connected_count} endpoint(s)",
            )
        else:
            self.report({'INFO'}, f"Adopted native Bézier '{obj.name}' as a CPC custom section")
        return {'FINISHED'}


class CPC_OT_DeleteLastPart(Operator):
    bl_idname = "cpc.delete_last_part"
    bl_label = "Delete Last Part"
    bl_description = "Remove the most recently committed profile part"
    bl_options = {'REGISTER', 'UNDO'}

    def execute(self, context):
        parts = _active_builder_parts(context.scene, _settings(context))
        if not parts:
            self.report({'INFO'}, "No profile parts to remove")
            return {'CANCELLED'}
        obj = parts[-1]
        instance_id = str(obj.get("cpc_arch_instance_id", "") or "").strip()
        if instance_id:
            group = [part for part in parts if str(part.get("cpc_arch_instance_id", "") or "").strip() == instance_id]
            for part in list(group):
                _remove_part_object(part)
            self.report({'INFO'}, f"Removed Architectural Component ({len(group)} parts)")
        else:
            _remove_part_object(obj)
        return {'FINISHED'}


class CPC_OT_ClearParts(Operator):
    bl_idname = "cpc.clear_parts"
    bl_label = "Clear Parts"
    bl_description = "Remove all modular profile-construction parts"
    bl_options = {'REGISTER', 'UNDO'}

    def execute(self, context):
        for obj in list(_active_builder_parts(context.scene, _settings(context), include_preview=True)):
            data = obj.data if obj.type == 'CURVE' else None
            bpy.data.objects.remove(obj, do_unlink=True)
            if data and data.users == 0:
                bpy.data.curves.remove(data)
        return {'FINISHED'}


class CPC_OT_CommitProfile(Operator):
    bl_idname = "cpc.commit_profile"
    bl_label = "Commit Profile"
    bl_description = "Commit the active construction session, or update a reopened committed profile in place"
    bl_options = {'REGISTER', 'UNDO'}

    profile_name: StringProperty(name="Profile Name", default="CPC_Profile")

    def execute(self, context):
        settings = _settings(context)
        parts = _active_builder_parts(context.scene, settings)
        if not parts:
            self.report({'ERROR'}, "Place at least one profile part first")
            return {'CANCELLED'}

        commit_mode = 'SAMPLED'
        chains = []
        fallback_reason = ""

        if settings.preserve_bezier:
            bezier_splines = []
            for obj in parts:
                splines, reason = geometry.bezier_splines_world(obj)
                if splines is None:
                    fallback_reason = f"{obj.name}: {reason}"
                    break
                bezier_splines.extend(splines)

            if not fallback_reason and bezier_splines:
                chains = geometry.stitch_bezier_splines(bezier_splines, settings.merge_tolerance)
                if chains:
                    commit_mode = 'BEZIER'
                else:
                    fallback_reason = "no usable Bézier chains were produced"

        if commit_mode == 'SAMPLED':
            sampled = []
            for obj in parts:
                sampled.extend(geometry.sample_curve_object_world(obj, settings.sample_resolution))
            if not sampled:
                self.report({'ERROR'}, "No usable curve splines found in profile parts")
                return {'CANCELLED'}
            chains = geometry.stitch_segments(sampled, settings.merge_tolerance)

        first = parts[0]
        first_anchor_index = int(first.get("cpc_anchor_index", 0))
        anchor = library.object_endpoint_world(first, first_anchor_index)
        coll = library.ensure_profile_collection(context.scene)
        # Validate before replacing the committed geometry.
        profile_frame=profile_transforms.build_profile_frame(anchor)
        try:
            recipe_records=profile_presets.migrate_recipe_records(
                profile_transforms.normalize_recipe_records(_component_recipe_snapshot(parts),profile_frame),
                profile_presets.CURRENT_RECIPE_SCHEMA)
        except Exception as exc:
            self.report({'ERROR'},f"Cannot commit recipe: {exc}")
            return {'CANCELLED'}

        editing_profile_id = str(getattr(settings, "editing_profile_id", "") or "").strip()
        updating_existing = bool(editing_profile_id)
        profile = None
        preserved_placement = profile_transforms.neutral_profile_placement()

        if updating_existing:
            candidate = settings.active_profile
            if candidate and str(candidate.get("cpc_profile_id", "")).strip() == editing_profile_id:
                profile = candidate
            if profile is None:
                profile = _profile_for_id(editing_profile_id)
            if profile is None:
                self.report({'ERROR'}, "The profile being edited no longer exists")
                return {'CANCELLED'}
            preserved_placement = profile_transforms.profile_placement_state(profile)

            # Generate replacement data through the proven profile builder, then
            # swap it onto the existing profile object. Existing sweeps continue
            # referencing the same bevel-object pointer and update automatically.
            if commit_mode == 'BEZIER':
                temp = geometry.create_profile_curve_bezier(
                    f"{profile.name}_Rebuild", chains, anchor, coll
                )
            else:
                temp = geometry.create_profile_curve(f"{profile.name}_Rebuild", chains, anchor, coll)
            new_data = temp.data
            old_data = profile.data
            profile.data = new_data
            profile["cpc_anchor_world"] = tuple(anchor)
            bpy.data.objects.remove(temp, do_unlink=True)
            if old_data and old_data.users == 0 and old_data.name in bpy.data.curves:
                bpy.data.curves.remove(old_data)
            profile_id = editing_profile_id
        else:
            if commit_mode == 'BEZIER':
                profile = geometry.create_profile_curve_bezier(
                    self.profile_name, chains, anchor, coll
                )
            else:
                profile = geometry.create_profile_curve(self.profile_name, chains, anchor, coll)
            profile_id = _ensure_profile_id(profile)

        if commit_mode == 'BEZIER' and any(o.get("cpc_arch_component_id") == "BEZIER_PROFILE" for o in parts):
            profile.data.resolution_u = profile.data.render_resolution_u = primitives.BEZIER_PROFILE_RESOLUTION
            for spline in profile.data.splines:
                spline.resolution_u = primitives.BEZIER_PROFILE_RESOLUTION

        # Once committed, every part belongs explicitly to this profile rather
        # than the transient build session.
        for obj in parts:
            obj["cpc_owner_profile_id"] = profile_id
            obj.pop("cpc_build_session_id", None)

        profile["cpc_profile_id"] = profile_id
        profile["cpc_commit_geometry"] = commit_mode

        # Persist all component transforms relative to one normalized profile frame.
        # The commit anchor becomes frame origin while the world-axis basis is retained,
        # so intrinsic profile orientation is preserved.
        profile["cpc_recipe_version"] = profile_presets.CURRENT_RECIPE_SCHEMA
        profile["cpc_recipe_transform_version"] = profile_transforms.PROFILE_TRANSFORM_SCHEMA
        profile["cpc_recipe_frame_policy"] = profile_transforms.PROFILE_FRAME_POLICY
        profile["cpc_recipe_frame_json"] = profile_transforms.matrix_to_json(profile_frame)
        profile["cpc_recipe_json"] = json.dumps(recipe_records, sort_keys=True)
        settings.editing_profile_id = ""
        settings.build_session_id = ""

        # New/rebuilt curve data is canonical geometry.  Rebase it neutrally,
        # then reapply the complete-profile placement state in one pass so
        # Recommit never bakes interaction order into the recipe.
        properties.bake_live_profile_adjustment(settings, profile)
        settings.active_profile = profile
        properties.set_profile_placement_state(
            settings, context, profile, state=preserved_placement
        )
        profile["cpc_recipe_geometry_hash"] = user_profiles.curve_authority_hash(profile)

        if settings.hide_builder_parts:
            for obj in parts:
                obj.hide_set(True)
                obj.hide_render = True

        for obj in context.selected_objects:
            obj.select_set(False)
        profile.hide_set(False)
        profile.select_set(True)
        context.view_layer.objects.active = profile
        _refresh_profile_dependents(context, profile)

        if fallback_reason and settings.preserve_bezier:
            self.report(
                {'WARNING'},
                f"Preserve Bézier unavailable ({fallback_reason}); used sampled commit",
            )
        elif updating_existing:
            self.report(
                {'INFO'},
                f"Updated profile '{profile.name}' from {len(parts)} parts as {commit_mode.lower()}",
            )
        else:
            self.report(
                {'INFO'},
                f"Created profile '{profile.name}' from {len(parts)} parts as {commit_mode.lower()}",
            )
        return {'FINISHED'}


def _reopen_profile_candidate(context, settings=None):
    """Prefer a directly selected committed CPC profile, then fall back to Active Profile.

    Direct viewport selection is the natural editing workflow.  The separate
    Active Profile pointer remains useful for sweep operations, so editing only
    overrides it when the active Blender object is itself an editable committed
    CPC profile.
    """
    obj = getattr(context, "object", None)
    if (
        obj
        and obj.type == 'CURVE'
        and obj.get("cpc_profile")
        and not obj.get("cpc_part")
        and obj.get("cpc_recipe_json")
    ):
        return obj

    settings = settings or (getattr(context.scene, "cpc_settings", None) if context.scene else None)
    profile = getattr(settings, "active_profile", None) if settings else None
    if profile and profile.type == 'CURVE' and profile.get("cpc_profile") and profile.get("cpc_recipe_json"):
        return profile
    return None


class CPC_OT_ReopenProfile(Operator):
    bl_idname = "cpc.reopen_profile"
    bl_label = "Edit Active Profile"
    bl_description = "Reopen the selected or active committed profile as its original parametric construction parts"
    bl_options = {'REGISTER', 'UNDO'}

    @classmethod
    def poll(cls, context):
        settings = getattr(context.scene, "cpc_settings", None) if context.scene else None
        return _reopen_profile_candidate(context, settings) is not None

    def execute(self, context):
        settings = _settings(context)
        profile = _reopen_profile_candidate(context, settings)
        if not profile:
            self.report({'ERROR'}, "Selected or active profile has no CPC construction recipe")
            return {'CANCELLED'}

        # Keep the sweep/profile pointer synchronized when editing is initiated
        # directly from a selected committed profile.
        if settings.active_profile != profile:
            settings.active_profile = profile

        profile_id = _ensure_profile_id(profile)
        restored, warnings = _restore_recipe_parts(context, profile)
        if not restored:
            self.report({'ERROR'}, warnings[0] if warnings else "Could not restore profile parts")
            return {'CANCELLED'}

        settings.editing_profile_id = profile_id
        settings.build_session_id = ""

        for obj in context.selected_objects:
            obj.select_set(False)
        restored[0].select_set(True)
        context.view_layer.objects.active = restored[0]

        # 0.4.2 approval requires draw handlers to remain lazy.  Editing is an
        # explicit user-triggered CPC action, so this is the correct moment to
        # create them when Viewport Guides is enabled.
        if bool(getattr(settings, "viewport_guides", True)):
            viewport_overlay.ensure_handlers()
            viewport_overlay.tag_redraw_all(context)

        if warnings:
            self.report({'WARNING'}, f"Reopened {len(restored)} parts; {len(warnings)} item(s) could not be fully restored")
        else:
            self.report({'INFO'}, f"Reopened '{profile.name}' with {len(restored)} editable parts")
        return {'FINISHED'}


class CPC_OT_CancelProfileEdit(Operator):
    bl_idname = "cpc.cancel_profile_edit"
    bl_label = "Cancel Profile Edit"
    bl_description = "Leave component editing without changing the committed profile; reopening restores the saved recipe"
    bl_options = {'REGISTER', 'UNDO'}

    @classmethod
    def poll(cls, context):
        settings = getattr(context.scene, "cpc_settings", None) if context.scene else None
        return bool(settings and str(getattr(settings, "editing_profile_id", "") or "").strip())

    def execute(self, context):
        settings = _settings(context)
        profile_id = str(settings.editing_profile_id or "").strip()
        for obj in _builder_parts(context.scene, include_preview=True, owner_profile_id=profile_id):
            obj.hide_set(True)
            obj.hide_render = True
        settings.editing_profile_id = ""

        profile = _profile_for_id(profile_id) or settings.active_profile
        if profile:
            for obj in context.selected_objects:
                obj.select_set(False)
            profile.hide_set(False)
            profile.select_set(True)
            context.view_layer.objects.active = profile
            settings.active_profile = profile

        self.report({'INFO'}, "Profile edit cancelled; committed profile left unchanged")
        return {'FINISHED'}


class CPC_OT_ShowParts(Operator):
    bl_idname = "cpc.show_parts"
    bl_label = "Show Builder Parts"
    bl_description = "Reveal modular profile parts for further editing"
    bl_options = {'REGISTER'}

    def execute(self, context):
        for obj in _active_builder_parts(context.scene, _settings(context), include_preview=True):
            obj.hide_set(False)
        return {'FINISHED'}


class CPC_OT_UseSelectedProfile(Operator):
    bl_idname = "cpc.use_selected_profile"
    bl_label = "Use Selected as Profile"
    bl_description = "Mark the selected 2D curve as the active sweep profile"
    bl_options = {'REGISTER', 'UNDO'}

    @classmethod
    def poll(cls, context):
        return context.object is not None and context.object.type == 'CURVE'

    def execute(self, context):
        obj = context.object
        obj["cpc_profile"] = True
        _settings(context).active_profile = obj
        self.report({'INFO'}, f"Active profile: {obj.name}")
        return {'FINISHED'}



class CPC_OT_SaveUserProfile(Operator):
    bl_idname = "cpc.save_user_profile"
    bl_label = "Save User Profile"
    bl_description = "Save the selected/active complete Curve as a reusable CPC preset with category metadata and an automatically generated thumbnail"
    bl_options = {'REGISTER'}

    preset_name: StringProperty(name="Preset Name", default="")
    description: StringProperty(name="Description", default="")
    category: StringProperty(name="Category", default="")
    tags: StringProperty(name="Tags", description="Comma-separated search tags", default="")
    source_collection: StringProperty(name="Source Collection", default="")
    source_reference: StringProperty(name="Source Reference", default="")
    source_url: StringProperty(name="Source URL", default="")
    source_license: StringProperty(name="Source License / Note", default="")
    overwrite_source: BoolProperty(name="Overwrite source preset", description="Explicitly replace the source library file instead of saving a new revision", default=False)
    confirm_overwrite: BoolProperty(name="Confirm replacement", description="I confirm replacing this source preset", default=False)
    overwrite_token: StringProperty(options={'HIDDEN','SKIP_SAVE'},default="")
    overwrite_name: StringProperty(options={'HIDDEN','SKIP_SAVE'},default="")
    inherited_name: StringProperty(options={'HIDDEN','SKIP_SAVE'},default="")
    inherited_revision: IntProperty(options={'HIDDEN','SKIP_SAVE'},default=0,min=0)

    @classmethod
    def poll(cls, context):
        settings = getattr(context.scene, "cpc_settings", None) if context.scene else None
        if settings and str(getattr(settings, "editing_profile_id", "") or "").strip():
            return False
        obj = context.object if context.object and context.object.type == 'CURVE' else None
        if obj and not obj.get("cpc_part"):
            return True
        profile = getattr(settings, "active_profile", None) if settings else None
        return bool(profile and profile.type == 'CURVE')

    def _source(self, context):
        settings = _settings(context)
        obj = context.object
        if obj and obj.type == 'CURVE' and not obj.get("cpc_part"):
            return obj
        return settings.active_profile

    def invoke(self, context, event):
        source = self._source(context)
        if not source:
            return {'CANCELLED'}
        settings = _settings(context)
        inherited = user_profiles.metadata_for_save(source,settings)
        self.preset_name = source.name
        current = user_profiles.category_filter_value(settings)
        self.category = inherited.get("category","") if inherited else (current if user_profiles.category_filter_is_real(settings) else "")
        self.description = inherited.get("description","")
        self.tags = ", ".join(inherited.get("tags",[]) or [])
        self.source_collection = inherited.get("source_collection","")
        self.source_reference = inherited.get("source_reference","")
        self.source_url = inherited.get("source_url","")
        self.source_license = inherited.get("source_license","")
        self.inherited_name = inherited.get("name","") or inherited.get("preset_id","")
        self.inherited_revision = int(inherited.get("revision",1)) if self.inherited_name else 0
        self.overwrite_source = False
        self.confirm_overwrite = False
        candidate = user_profiles.overwrite_candidate(source,settings)
        self.overwrite_token = candidate["token"] if candidate else ""
        self.overwrite_name = candidate["document"].get("name","") if candidate else ""
        return context.window_manager.invoke_props_dialog(self, width=460)

    def draw(self, context):
        source = self._source(context)
        layout = self.layout
        layout.prop(self, "preset_name")
        layout.prop(self, "description")
        if self.inherited_name:
            box=layout.box()
            box.label(text=f"{self.inherited_name} • Rev {self.inherited_revision+1}")
            if self.overwrite_token:
                box.prop(self,"overwrite_source")
                if self.overwrite_source:
                    box.label(text=f"Replace: {self.overwrite_name}",icon='ERROR')
                    box.prop(self,"confirm_overwrite")
                else:
                    box.label(text="New copy • source unchanged")
            else:
                box.label(text="New copy • source changed or missing")

        classification = layout.box()
        classification.label(text="Library Info", icon='ASSET_MANAGER')
        classification.prop(self, "category")
        classification.prop(self, "tags")
        hint = classification.row()
        hint.enabled = False
        hint.label(text="Tags: comma-separated")

        source_box = layout.box()
        source_box.label(text="Source (Optional)", icon='INFO')
        source_box.prop(self, "source_collection")
        source_box.prop(self, "source_reference")
        source_box.prop(self, "source_url")
        source_box.prop(self, "source_license")

        if source:
            preset_type, reason = user_profiles.profile_type_for_save(source)
            box = layout.box()
            box.label(text="Editable CPC Profile" if preset_type == 'PARAMETRIC' else "Static Curve Profile",
                      icon='MODIFIER' if preset_type == 'PARAMETRIC' else 'CURVE_DATA')
            info = box.row()
            info.enabled = False
            info.label(text=reason)

    def execute(self, context):
        source = self._source(context)
        if not source:
            self.report({'ERROR'}, "No complete Curve profile is available")
            return {'CANCELLED'}
        if self.overwrite_source and (not self.confirm_overwrite or not self.overwrite_token):
            self.report({'ERROR'},"Confirm replacement of the source preset, or choose Save New")
            return {'CANCELLED'}
        try:
            result = user_profiles.save_profile_preset(
                source,
                _settings(context),
                self.preset_name,
                EXTENSION_VERSION,
                description=self.description,
                category=self.category,
                tags=self.tags,
                source_collection=self.source_collection,
                source_reference=self.source_reference,
                source_url=self.source_url,
                source_license=self.source_license,
                overwrite_token=self.overwrite_token if self.overwrite_source else "",
            )
        except Exception as exc:
            self.report({'ERROR'}, f"Could not save User Profile: {exc}")
            return {'CANCELLED'}
        kind = "editable CPC" if result["profile_type"] == 'PARAMETRIC' else "static"
        if result.get("thumbnail_error"):
            self.report({'WARNING'}, f"Saved {kind} preset; thumbnail failed: {result['thumbnail_error']}")
        else:
            self.report({'INFO'}, f"Saved {kind} preset '{result['name']}' with thumbnail")
        return {'FINISHED'}


class CPC_OT_AddUserProfileCategory(Operator):
    bl_idname = "cpc.add_user_profile_category"
    bl_label = "Add User Profile Category"
    bl_description = "Add a user-managed category to the active CPC profile library"
    bl_options = {'REGISTER'}

    category_name: StringProperty(name="Category", default="")

    def invoke(self, context, event):
        self.category_name = ""
        return context.window_manager.invoke_props_dialog(self, width=360)

    def draw(self, context):
        self.layout.prop(self, "category_name")

    def execute(self, context):
        try:
            category = user_profiles.add_category(_settings(context), self.category_name)
        except Exception as exc:
            self.report({'ERROR'}, f"Could not add category: {exc}")
            return {'CANCELLED'}
        self.report({'INFO'}, f"Added category '{category}'")
        return {'FINISHED'}


class CPC_OT_RenameUserProfileCategory(Operator):
    bl_idname = "cpc.rename_user_profile_category"
    bl_label = "Manage User Profile Category"
    bl_description = "Rename the selected real category and update matching preset metadata without changing geometry or thumbnails"
    bl_options = {'REGISTER'}

    old_name: StringProperty(name="Current Category", default="", options={'HIDDEN'})
    new_name: StringProperty(name="Rename To", default="")

    @classmethod
    def poll(cls, context):
        settings = getattr(context.scene, "cpc_settings", None) if context.scene else None
        return bool(settings and user_profiles.category_filter_is_real(settings))

    def invoke(self, context, event):
        self.old_name = user_profiles.category_filter_value(_settings(context))
        self.new_name = self.old_name
        return context.window_manager.invoke_props_dialog(self, width=400)

    def draw(self, context):
        layout = self.layout
        row = layout.row()
        row.enabled = False
        row.label(text=f"Category: {self.old_name}")
        layout.prop(self, "new_name")

    def execute(self, context):
        try:
            new_name, changed = user_profiles.rename_category(_settings(context), self.old_name, self.new_name)
        except Exception as exc:
            self.report({'ERROR'}, f"Could not rename category: {exc}")
            return {'CANCELLED'}
        self.report({'INFO'}, f"Renamed category to '{new_name}' ({changed} preset{'s' if changed != 1 else ''} updated)")
        return {'FINISHED'}


class CPC_OT_EditUserProfileInfo(Operator):
    bl_idname = "cpc.edit_user_profile_info"
    bl_label = "Edit User Profile Info"
    bl_description = "Edit display/classification/source metadata without changing preset geometry, recipe, ID or thumbnail"
    bl_options = {'REGISTER'}

    preset_name: StringProperty(name="Preset Name", default="")
    description: StringProperty(name="Description", default="")
    category: StringProperty(name="Category", default="")
    tags: StringProperty(name="Tags", description="Comma-separated search tags", default="")
    source_collection: StringProperty(name="Source Collection", default="")
    source_reference: StringProperty(name="Source Reference", default="")
    source_url: StringProperty(name="Source URL", default="")
    source_license: StringProperty(name="Source License / Note", default="")

    @classmethod
    def poll(cls, context):
        settings = getattr(context.scene, "cpc_settings", None) if context.scene else None
        return bool(settings and str(getattr(settings, "user_profile_selected", "") or "") not in {"", "__NONE__"})

    def invoke(self, context, event):
        metadata = user_profiles.selected_metadata(_settings(context))
        if not metadata:
            return {'CANCELLED'}
        self.preset_name = metadata.get("name", "")
        self.description = metadata.get("description", "")
        self.category = metadata.get("category", "")
        self.tags = ", ".join(metadata.get("tags", []) or [])
        self.source_collection = metadata.get("source_collection", "")
        self.source_reference = metadata.get("source_reference", "")
        self.source_url = metadata.get("source_url", "")
        self.source_license = metadata.get("source_license", "")
        return context.window_manager.invoke_props_dialog(self, width=460)

    def draw(self, context):
        layout = self.layout
        layout.prop(self, "preset_name")
        layout.prop(self, "description")
        classification = layout.box()
        classification.label(text="Library Info", icon='ASSET_MANAGER')
        classification.prop(self, "category")
        classification.prop(self, "tags")
        source_box = layout.box()
        source_box.label(text="Source (Optional)", icon='INFO')
        source_box.prop(self, "source_collection")
        source_box.prop(self, "source_reference")
        source_box.prop(self, "source_url")
        source_box.prop(self, "source_license")
        note = layout.row()
        note.enabled = False
        note.label(text="Metadata only • geometry unchanged")

    def execute(self, context):
        settings = _settings(context)
        identifier = settings.user_profile_selected
        try:
            result = user_profiles.update_preset_metadata(
                settings,
                identifier,
                name=self.preset_name,
                description=self.description,
                category=self.category,
                tags=self.tags,
                source_collection=self.source_collection,
                source_reference=self.source_reference,
                source_url=self.source_url,
                source_license=self.source_license,
            )
        except Exception as exc:
            self.report({'ERROR'}, f"Could not edit User Profile info: {exc}")
            return {'CANCELLED'}
        self.report({'INFO'}, f"Updated preset info for '{result['name']}'")
        return {'FINISHED'}


class CPC_OT_LoadUserProfile(Operator):
    bl_idname = "cpc.load_user_profile"
    bl_label = "Load User Profile"
    bl_description = "Instantiate the selected reusable profile and make it the active sweep profile"
    bl_options = {'REGISTER', 'UNDO'}

    @classmethod
    def poll(cls, context):
        settings = getattr(context.scene, "cpc_settings", None) if context.scene else None
        return bool(settings and str(getattr(settings, "user_profile_selected", "") or "") not in {"", "__NONE__"})

    def execute(self, context):
        settings = _settings(context)
        try:
            obj, document = user_profiles.load_profile_preset(context, settings, settings.user_profile_selected)
        except Exception as exc:
            self.report({'ERROR'}, f"Could not load User Profile: {exc}")
            return {'CANCELLED'}
        if document["profile_type"] == 'ASSEMBLY':
            self.report({'INFO'}, "Loaded assembly. Use Assembly > Edit Assembly.")
        elif document["profile_type"] == 'PARAMETRIC':
            self.report({'INFO'}, f"Loaded editable CPC preset '{obj.name}'")
        else:
            self.report({'INFO'}, f"Loaded static profile preset '{obj.name}'")
        return {'FINISHED'}


class CPC_OT_DeleteUserProfile(Operator):
    bl_idname = "cpc.delete_user_profile"
    bl_label = "Delete User Profile"
    bl_description = "Delete the selected preset and its generated thumbnail"
    bl_options = {'REGISTER'}

    @classmethod
    def poll(cls, context):
        settings = getattr(context.scene, "cpc_settings", None) if context.scene else None
        return bool(settings and str(getattr(settings, "user_profile_selected", "") or "") not in {"", "__NONE__"})

    def invoke(self, context, event):
        return context.window_manager.invoke_confirm(self, event)

    def execute(self, context):
        settings = _settings(context)
        try:
            user_profiles.delete_preset(settings, settings.user_profile_selected)
        except Exception as exc:
            self.report({'ERROR'}, f"Could not delete User Profile: {exc}")
            return {'CANCELLED'}
        self.report({'INFO'}, "User Profile deleted")
        return {'FINISHED'}


class CPC_OT_RefreshUserProfiles(Operator):
    bl_idname = "cpc.refresh_user_profiles"
    bl_label = "Refresh User Profiles"
    bl_description = "Rescan profile and assembly presets and regenerate missing thumbnails"
    bl_options = {'REGISTER'}

    def execute(self, context):
        user_profiles.refresh_library(_settings(context), force_reload=True)
        self.report({'INFO'}, "User Profile library refreshed")
        return {'FINISHED'}


class CPC_OT_SweepSelectedEdges(Operator):
    bl_idname = "cpc.sweep_selected_edges"
    bl_label = "Sweep Selected Edges"
    bl_description = "Create an editable curve from selected mesh edges and bevel it with the active profile"
    bl_options = {'REGISTER', 'UNDO'}

    @classmethod
    def poll(cls, context):
        obj = context.object
        return obj is not None and obj.type == 'MESH' and obj.mode == 'EDIT'

    def execute(self, context):
        settings = _settings(context)
        profile = settings.active_profile
        if not profile or profile.type != 'CURVE':
            self.report({'ERROR'}, "Choose or commit an active profile first")
            return {'CANCELLED'}

        source = context.object
        try:
            from . import edge_sets
            paths,flags=geometry.selected_edge_paths_world(source,include_cyclic=True)
            sweep=edge_sets.create(self,context,source,profile,paths,flags)
        except Exception as exc:
            self.report({'ERROR'},str(exc))
            return {'CANCELLED'}

        if not settings.sweep_keep_edit:
            bpy.ops.object.mode_set(mode='OBJECT')
            for obj in list(context.selected_objects):
                obj.select_set(False)
            sweep.select_set(True)
            context.view_layer.objects.active = sweep

        self.report({'INFO'}, f"Created {sweep.get('cpc_path_mode', '3D')} sweep '{sweep.name}' from {len(paths)} edge path(s)")
        return {'FINISHED'}


def _finish_sweep_settings(op,context,path,settings,*,refresh=True):
    try:
        ok,message=geometry.ensure_smooth_by_angle(context,path,settings.smooth_angle,enabled=settings.smooth_by_angle)
    except Exception as exc:
        ok,message=False,str(exc)
    path["cpc_smooth_by_angle_enabled"]=bool(settings.smooth_by_angle and ok)
    path["cpc_smooth_angle"]=float(settings.smooth_angle)
    if settings.smooth_by_angle and not ok:
        op.report({'WARNING'},f"Sweep updated, but smoothing unavailable: {message}")
    if refresh:
        context.view_layer.update()
        viewport_overlay.tag_redraw_all(context)


class CPC_OT_ApplyProfileToCurve(Operator):
    bl_idname="cpc.apply_profile_to_curve"
    bl_label="Apply Profile to Curve"
    bl_description="Use active CPC profile and current path settings on the selected curve only"
    bl_options={'REGISTER','UNDO'}

    @classmethod
    def poll(cls,context):
        return geometry.is_sweep_target(context.object)

    def execute(self,context):
        settings=_settings(context)
        profile=settings.active_profile
        path=context.object
        if not profile or not profile.get("cpc_profile") or path==profile:
            self.report({'ERROR'},"Choose a committed CPC profile and a separate path")
            return {'CANCELLED'}
        try:
            geometry.validate_bevel_profile(profile)
            geometry.validate_existing_path_mode(path.data,settings.sweep_path_mode)
            properties.ensure_profile_placement_applied(settings,context,profile)
            geometry.apply_sweep_settings(path,settings,profile)
        except Exception as exc:
            self.report({'ERROR'},str(exc))
            return {'CANCELLED'}
        _finish_sweep_settings(self,context,path,settings)
        self.report({'INFO'},f"Applied '{profile.name}' to '{path.name}'")
        return {'FINISHED'}


class CPC_OT_ApplySweepSettings(Operator):
    bl_idname="cpc.apply_sweep_settings"
    bl_label="Apply Path Settings"
    bl_description="Apply current path settings to the selected sweep without changing its profile"
    bl_options={'REGISTER','UNDO'}

    @classmethod
    def poll(cls,context):
        return bool(geometry.sweep_profile(context.object))

    def execute(self,context):
        path=context.object
        settings=_settings(context)
        try: geometry.apply_sweep_settings(path,settings,geometry.sweep_profile(path))
        except Exception as exc:
            self.report({'ERROR'},str(exc))
            return {'CANCELLED'}
        _finish_sweep_settings(self,context,path,settings)
        return {'FINISHED'}


class CPC_OT_FixMiters(Operator):
    bl_idname="cpc.fix_miters"
    bl_label="Straighten and Miter"
    bl_description="Rebuild from corner points with Vector handles. Removes curved handles and redundant straight points"
    bl_options={'REGISTER','UNDO'}

    def invoke(self,c,event):
        if any(bp.handle_left_type!='VECTOR' or bp.handle_right_type!='VECTOR'
               for sp in c.object.data.splines for bp in sp.bezier_points):
            return c.window_manager.invoke_confirm(self,event,message="Replace curved segments with straight edges?")
        return self.execute(c)

    @classmethod
    def poll(cls,c):
        return bool(geometry.sweep_profile(c.object) and geometry.is_sweep_target(c.object))

    def execute(self,c):
        try:geometry.fix_miters(c.object)
        except (ValueError,RuntimeError) as exc:
            self.report({'WARNING'},str(exc))
            return {'CANCELLED'}
        c.view_layer.update()
        viewport_overlay.tag_redraw_all(c)
        return {'FINISHED'}


class CPC_OT_ReadSweepSettings(Operator):
    bl_idname="cpc.read_sweep_settings"
    bl_label="Read Selected Path Settings"
    bl_description="Copy selected sweep settings to the editable creation controls"
    bl_options={'REGISTER','UNDO'}

    @classmethod
    def poll(cls,context):
        return bool(geometry.sweep_profile(context.object))

    def execute(self,context):
        obj=context.object
        s=_settings(context)
        s.sweep_path_mode="AUTO" if obj.data.dimensions=="2D" and abs(obj.matrix_world.col[2].z)<.99999 else obj.data.dimensions
        s.path_resolution=obj.data.resolution_u
        s.twist_mode=obj.data.twist_mode
        s.fill_caps=obj.data.use_fill_caps
        s.smooth_by_angle=any(geometry.is_cpc_smooth_by_angle(mod) for mod in obj.modifiers)
        s.smooth_angle=float(obj.get("cpc_smooth_angle",math.radians(30)))
        return {'FINISHED'}


class CPC_OT_UseSweepProfile(Operator):
    bl_idname="cpc.use_sweep_profile"
    bl_label="Use Sweep Profile"
    bl_description="Set the selected sweep's bevel profile as the active CPC profile"
    bl_options={'REGISTER','UNDO'}

    @classmethod
    def poll(cls,context):
        return bool(geometry.sweep_profile(context.object))

    def execute(self,context):
        _settings(context).active_profile=geometry.sweep_profile(context.object)
        return {'FINISHED'}


class CPC_OT_MakeSweepProfileIndependent(Operator):
    bl_idname="cpc.make_sweep_profile_independent"
    bl_label="Make Profile Independent"
    bl_description="Copy the selected sweep's profile and recipe, without affecting other sweeps or overwriting the library source"
    bl_options={'REGISTER','UNDO'}

    @classmethod
    def poll(cls,context):
        return bool(geometry.sweep_profile(context.object) and not str(getattr(_settings(context),"editing_profile_id","") or ""))

    def execute(self,context):
        path=context.object
        source=geometry.sweep_profile(path)
        if not source: return {'CANCELLED'}
        copy=None
        new_path_data=None
        old_path_data=path.data
        old_active=_settings(context).active_profile
        old_name=path.get("cpc_profile_name")
        try:
            raw=source.get("cpc_recipe_json")
            # Never make a stale recipe authoritative simply by copying it.
            authoritative=properties._profile_recipe_was_authoritative(source)
            records=None
            if raw:
                records=profile_presets.remap_recipe_identities(
                    profile_presets.migrate_recipe_records(json.loads(raw),int(source.get("cpc_recipe_version",0))))
            copy=source.copy()
            copy.data=source.data.copy()
            copy.name=f"{source.name}_Independent"
            copy["cpc_profile_id"]=f"profile-{uuid.uuid4()}"
            # A detached library source must never offer overwrite of the original.
            for key in ("cpc_user_preset_id","cpc_user_preset_type","cpc_library_metadata_json","cpc_assembly_preset","cpc_assembly_digest"):
                copy.pop(key,None)
            if records is not None:
                copy["cpc_recipe_json"]=json.dumps(records,sort_keys=True)
                copy["cpc_recipe_version"]=profile_presets.CURRENT_RECIPE_SCHEMA
                copy.pop("cpc_recipe_geometry_hash",None)
            library.ensure_profile_collection(context.scene).objects.link(copy)
            context.view_layer.update()
            if records is not None and authoritative:
                copy["cpc_recipe_geometry_hash"]=user_profiles.curve_authority_hash(copy)
            new_path_data=old_path_data.copy()
            new_path_data.bevel_object=copy
            path.data=new_path_data
            path["cpc_profile_name"]=copy.name
            _settings(context).active_profile=copy
        except Exception as exc:
            if path.data!=old_path_data: path.data=old_path_data
            if old_name is None: path.pop("cpc_profile_name",None)
            else: path["cpc_profile_name"]=old_name
            if _settings(context).active_profile!=old_active: _settings(context).active_profile=old_active
            if new_path_data is not None and new_path_data.users==0: bpy.data.curves.remove(new_path_data)
            if copy is not None: _remove_part_object(copy)
            self.report({'ERROR'},f"Could not isolate profile: {exc}")
            return {'CANCELLED'}
        if old_path_data.users==0: bpy.data.curves.remove(old_path_data)
        _refresh_profile_dependents(context,copy)
        self.report({'INFO'},f"Created independent profile '{copy.name}'")
        return {'FINISHED'}


class CPC_OT_ReverseSweepPath(Operator):
    bl_idname="cpc.reverse_sweep_path"
    bl_label="Reverse Path"
    bl_description="Reverse all splines of the selected sweep using Blender's native curve direction operation"
    bl_options={'REGISTER','UNDO'}

    @classmethod
    def poll(cls,context):
        return bool(geometry.sweep_profile(context.object))

    def execute(self,context):
        path=context.object
        selected=list(context.selected_objects)
        old=path.data
        staged=old.copy()
        try:
            path.data=staged
            for obj in selected:
                if obj!=path: obj.select_set(False)
            path.select_set(True)
            bpy.ops.object.mode_set(mode='EDIT')
            bpy.ops.curve.select_all(action='SELECT')
            result=bpy.ops.curve.switch_direction()
            if 'FINISHED' not in result: raise ValueError("Native curve reversal cancelled")
            bpy.ops.object.mode_set(mode='OBJECT')
        except Exception as exc:
            if path.mode=='EDIT': bpy.ops.object.mode_set(mode='OBJECT')
            path.data=old
            if staged.users==0: bpy.data.curves.remove(staged)
            self.report({'ERROR'},f"Could not reverse path: {exc}")
            return {'CANCELLED'}
        finally:
            for obj in selected: obj.select_set(True)
        if old.users==0: bpy.data.curves.remove(old)
        path.update_tag()
        return {'FINISHED'}


def _selected_parametric_component(context):
    obj = getattr(context, "object", None)
    if (
        obj
        and obj.type == 'CURVE'
        and obj.get("cpc_part")
        and obj.get("cpc_parametric")
        and not obj.get("cpc_preview")
    ):
        return obj
    return None


class CPC_OT_ComponentResize(Operator):
    bl_idname = "cpc.component_resize"
    bl_label = "Resize CPC Component"
    bl_description = "Uniformly resize CPC construction dimensions while keeping Blender Object Scale unchanged"
    bl_options = {'REGISTER', 'UNDO', 'BLOCKING'}

    _target = None
    _state = None
    _pivot_region = None
    _start_distance = 1.0
    _start_mouse_x = 0.0
    _numeric = ""
    _factor = 1.0

    @classmethod
    def poll(cls, context):
        return bool(
            context.mode == 'OBJECT'
            and context.area
            and context.area.type == 'VIEW_3D'
            and _selected_parametric_component(context)
        )

    def _apply_factor(self, context, factor):
        factor = max(float(factor), 0.001)
        if not viewport_semantics.apply_edit_value(
            self._target,
            "part_size",
            factor,
            self._state,
            context,
        ):
            return False
        self._factor = factor
        context.workspace.status_text_set(
            f"CPC Size {factor:.4f}× | Type factor • Shift Fine • Ctrl Snap • Shift+Ctrl Fine Snap • Enter / Esc"
        )
        if context.area:
            context.area.tag_redraw()
        return True

    def invoke(self, context, event):
        obj = _selected_parametric_component(context)
        if not obj:
            return {'CANCELLED'}

        try:
            state = viewport_semantics.capture_edit_state(obj, "part_size")
        except Exception as exc:
            self.report({'ERROR'}, f"Could not start CPC Size: {exc}")
            return {'CANCELLED'}

        self._target = obj
        self._state = state
        self._numeric = ""
        self._factor = 1.0
        self._start_mouse_x = float(event.mouse_region_x)

        region = getattr(context, "region", None)
        rv3d = getattr(getattr(context, "space_data", None), "region_3d", None)
        pivot = None
        if region and getattr(region, "type", "") == 'WINDOW' and rv3d:
            pivot = view3d_utils.location_3d_to_region_2d(
                region,
                rv3d,
                obj.matrix_world.translation,
                default=None,
            )
        self._pivot_region = pivot.copy() if pivot is not None else None
        if self._pivot_region is not None:
            mouse = Vector((event.mouse_region_x, event.mouse_region_y))
            self._start_distance = max((mouse - self._pivot_region).length, 8.0)
        else:
            self._start_distance = 1.0

        context.workspace.status_text_set(
            "CPC Size 1.0000× | Type factor • Shift Fine • Ctrl Snap • Shift+Ctrl Fine Snap • Enter / Esc"
        )
        context.window_manager.modal_handler_add(self)
        return {'RUNNING_MODAL'}

    def modal(self, context, event):
        if event.type == 'MOUSEMOVE' and not self._numeric:
            if self._pivot_region is not None:
                mouse = Vector((event.mouse_region_x, event.mouse_region_y))
                raw = max((mouse - self._pivot_region).length / self._start_distance, 0.001)
            else:
                raw = max(math.exp((float(event.mouse_region_x) - self._start_mouse_x) * 0.005), 0.001)
            factor = semantic_gestures.resize_factor(
                raw,
                shift=bool(event.shift),
                ctrl=bool(event.ctrl),
            )
            self._apply_factor(context, factor)
            return {'RUNNING_MODAL'}

        if event.value == 'PRESS':
            if event.type in {'ESC', 'RIGHTMOUSE'}:
                viewport_semantics.restore_edit_state(
                    self._target,
                    "part_size",
                    self._state,
                    context,
                )
                context.workspace.status_text_set(None)
                return {'CANCELLED'}

            if event.type in {'LEFTMOUSE', 'RET', 'NUMPAD_ENTER'}:
                if self._numeric:
                    try:
                        value = float(self._numeric)
                    except ValueError:
                        value = self._factor
                    if value > 0.0:
                        self._apply_factor(context, value)
                context.workspace.status_text_set(None)
                return {'FINISHED'}

            if event.type == 'BACK_SPACE':
                self._numeric = self._numeric[:-1]
                if self._numeric:
                    try:
                        value = float(self._numeric)
                    except ValueError:
                        value = None
                    if value is not None and value > 0.0:
                        self._apply_factor(context, value)
                else:
                    self._apply_factor(context, 1.0)
                return {'RUNNING_MODAL'}

            char = CPC_OT_PlacePart._numeric_char(event)
            if char:
                if char == '-' or (char == '.' and '.' in self._numeric):
                    return {'RUNNING_MODAL'}
                self._numeric += char
                try:
                    value = float(self._numeric)
                except ValueError:
                    value = None
                if value is not None and value > 0.0:
                    self._apply_factor(context, value)
                return {'RUNNING_MODAL'}

        return {'RUNNING_MODAL'}


class CPC_OT_ComponentRotate(Operator):
    bl_idname = "cpc.component_rotate"
    bl_label = "Rotate CPC Component"
    bl_description = "Use Blender R as the semantic CPC Part Rotation offset"
    bl_options = {'REGISTER', 'UNDO', 'BLOCKING'}

    _target = None
    _start_rotation = 0.0
    _start_mouse_x = 0.0
    _numeric = ""

    @classmethod
    def poll(cls, context):
        return bool(
            context.mode == 'OBJECT'
            and context.area
            and context.area.type == 'VIEW_3D'
            and _selected_parametric_component(context)
        )

    def _apply_delta(self, context, delta):
        target = semantic_gestures.rotation_target(
            self._start_rotation,
            delta=delta,
        )
        self._apply_target(context, target)

    def _apply_target(self, context, target):
        target = float(target)
        self._target.cpc_part_rotation = target
        delta = target - self._start_rotation
        context.workspace.status_text_set(
            f"CPC Part Rotation Δ {math.degrees(delta):.2f}° "
            f"(Total {math.degrees(target):.2f}°) | Type angle • Shift Fine • Ctrl Snap • Shift+Ctrl Fine Snap • Enter / Esc"
        )
        if context.area:
            context.area.tag_redraw()

    def invoke(self, context, event):
        obj = _selected_parametric_component(context)
        if not obj:
            return {'CANCELLED'}
        self._target = obj
        self._start_rotation = float(getattr(obj, "cpc_part_rotation", 0.0))
        self._start_mouse_x = float(event.mouse_region_x)
        self._numeric = ""
        context.workspace.status_text_set(
            f"CPC Part Rotation 0.00° (Total {math.degrees(self._start_rotation):.2f}°) | "
            "Type angle • Shift Fine • Ctrl Snap • Shift+Ctrl Fine Snap • Enter / Esc"
        )
        context.window_manager.modal_handler_add(self)
        return {'RUNNING_MODAL'}

    def modal(self, context, event):
        if event.type == 'MOUSEMOVE' and not self._numeric:
            raw_delta = (float(event.mouse_region_x) - self._start_mouse_x) * 0.005
            delta = semantic_gestures.rotation_delta(
                raw_delta,
                shift=bool(event.shift),
                ctrl=bool(event.ctrl),
                snap_radians=math.radians(
                    float(_settings(context).rotation_snap_degrees)
                ),
            )
            self._apply_delta(context, delta)
            return {'RUNNING_MODAL'}

        if event.value == 'PRESS':
            if event.type in {'ESC', 'RIGHTMOUSE'}:
                self._target.cpc_part_rotation = self._start_rotation
                context.workspace.status_text_set(None)
                return {'CANCELLED'}

            if event.type in {'LEFTMOUSE', 'RET', 'NUMPAD_ENTER'}:
                if self._numeric and self._numeric not in {'-', '.', '-.'}:
                    try:
                        self._apply_target(
                            context,
                            semantic_gestures.rotation_target(
                                self._start_rotation,
                                typed_degrees=self._numeric,
                            ),
                        )
                    except ValueError:
                        pass
                context.workspace.status_text_set(None)
                return {'FINISHED'}

            if event.type == 'BACK_SPACE':
                self._numeric = self._numeric[:-1]
                if self._numeric and self._numeric not in {'-', '.', '-.'}:
                    try:
                        self._apply_target(
                            context,
                            semantic_gestures.rotation_target(
                                self._start_rotation,
                                typed_degrees=self._numeric,
                            ),
                        )
                    except ValueError:
                        pass
                else:
                    self._apply_delta(context, 0.0)
                return {'RUNNING_MODAL'}

            char = CPC_OT_PlacePart._numeric_char(event)
            if char:
                if char == '-' and self._numeric:
                    return {'RUNNING_MODAL'}
                if char == '.' and '.' in self._numeric:
                    return {'RUNNING_MODAL'}
                self._numeric += char
                if self._numeric not in {'-', '.', '-.'}:
                    try:
                        self._apply_target(
                            context,
                            semantic_gestures.rotation_target(
                                self._start_rotation,
                                typed_degrees=self._numeric,
                            ),
                        )
                    except ValueError:
                        pass
                return {'RUNNING_MODAL'}

        return {'RUNNING_MODAL'}


def _selected_committed_profile(context):
    obj = getattr(context, "object", None)
    if (
        obj
        and obj.type == 'CURVE'
        and obj.get("cpc_profile")
        and not obj.get("cpc_part")
        and not obj.get("cpc_preview")
    ):
        return obj
    return None


class CPC_OT_ProfileResize(Operator):
    bl_idname = "cpc.profile_resize"
    bl_label = "Resize CPC Profile"
    bl_description = "Use Blender S as the committed profile's semantic CPC Uniform Scale"
    bl_options = {'REGISTER', 'UNDO', 'BLOCKING'}

    _target = None
    _settings_ref = None
    _start_state = None
    _original_state = None
    _original_scale = None
    _pivot_region = None
    _start_distance = 1.0
    _start_mouse_x = 0.0
    _numeric = ""
    _factor = 1.0
    _did_apply = False

    @classmethod
    def poll(cls, context):
        return bool(
            context.mode == 'OBJECT'
            and context.area
            and context.area.type == 'VIEW_3D'
            and _selected_committed_profile(context)
        )

    def _set_status(self, context):
        total = float(self._start_state["uniform_scale"]) * float(self._factor)
        context.workspace.status_text_set(
            f"CPC Profile Size {self._factor:.4f}× | Uniform Scale {total:.4f} | "
            "Type factor • Shift Fine • Ctrl Snap • Shift+Ctrl Fine Snap • Enter / Esc"
        )

    def _apply_factor(self, context, factor):
        try:
            target_state = profile_transforms.apply_profile_resize_factor(
                self._start_state,
                max(float(factor), 0.001),
            )
        except profile_transforms.ProfileTransformError as exc:
            self.report({'ERROR'}, str(exc))
            return False

        # CPC owns complete-profile placement. Any positive uniform Object
        # Scale captured at invoke is migrated into the semantic Uniform Scale
        # and Offset X/Y baseline exactly once, preserving the visible result.
        connected_transforms.end_profile_transform(self._target)
        self._target.scale = (1.0, 1.0, 1.0)
        properties.set_profile_placement_state(
            self._settings_ref,
            context,
            self._target,
            state=target_state,
        )
        connected_transforms.end_profile_transform(self._target)
        self._factor = max(float(factor), 0.001)
        self._did_apply = True
        self._set_status(context)
        if context.area:
            context.area.tag_redraw()
        return True

    def _restore_original(self, context):
        if not self._target:
            return
        connected_transforms.end_profile_transform(self._target)
        self._target.scale = (1.0, 1.0, 1.0)
        properties.set_profile_placement_state(
            self._settings_ref,
            context,
            self._target,
            state=self._original_state,
        )
        self._target.scale = self._original_scale
        self._target.update_tag()
        connected_transforms.end_profile_transform(self._target)
        try:
            context.view_layer.update()
        except Exception:
            pass

    def invoke(self, context, event):
        profile = _selected_committed_profile(context)
        if not profile:
            return {'CANCELLED'}

        settings = _settings(context)
        original_state = profile_transforms.profile_placement_state(profile)
        original_scale = tuple(float(value) for value in profile.scale)
        try:
            start_state = profile_transforms.capture_profile_resize_state(
                original_state,
                original_scale,
            )
        except profile_transforms.ProfileTransformError as exc:
            self.report({'ERROR'}, f"Cannot use CPC Uniform Scale: {exc}")
            return {'CANCELLED'}

        connected_transforms.end_profile_transform(profile)
        if settings.active_profile != profile:
            settings.active_profile = profile
        # The placement cache is session-local and topology-only validation
        # cannot detect direct point edits. Capture the current visible profile
        # unconditionally so both preview and cancellation use this gesture's
        # exact starting geometry.
        properties.capture_profile_adjust_baseline(profile)

        self._target = profile
        self._settings_ref = settings
        self._start_state = start_state
        self._original_state = original_state
        self._original_scale = original_scale
        self._numeric = ""
        self._factor = 1.0
        self._did_apply = False
        self._start_mouse_x = float(event.mouse_region_x)

        region = getattr(context, "region", None)
        rv3d = getattr(getattr(context, "space_data", None), "region_3d", None)
        pivot = None
        if region and getattr(region, "type", "") == 'WINDOW' and rv3d:
            pivot = view3d_utils.location_3d_to_region_2d(
                region,
                rv3d,
                profile.matrix_world.translation,
                default=None,
            )
        self._pivot_region = pivot.copy() if pivot is not None else None
        if self._pivot_region is not None:
            mouse = Vector((event.mouse_region_x, event.mouse_region_y))
            self._start_distance = max((mouse - self._pivot_region).length, 8.0)
        else:
            self._start_distance = 1.0

        self._set_status(context)
        context.window_manager.modal_handler_add(self)
        return {'RUNNING_MODAL'}

    def modal(self, context, event):
        if event.type == 'MOUSEMOVE' and not self._numeric:
            if self._pivot_region is not None:
                mouse = Vector((event.mouse_region_x, event.mouse_region_y))
                raw = max((mouse - self._pivot_region).length / self._start_distance, 0.001)
            else:
                raw = max(math.exp((float(event.mouse_region_x) - self._start_mouse_x) * 0.005), 0.001)
            factor = semantic_gestures.resize_factor(
                raw,
                shift=bool(event.shift),
                ctrl=bool(event.ctrl),
            )
            self._apply_factor(context, factor)
            return {'RUNNING_MODAL'}

        if event.value == 'PRESS':
            if event.type in {'ESC', 'RIGHTMOUSE'}:
                if self._did_apply:
                    self._restore_original(context)
                context.workspace.status_text_set(None)
                return {'CANCELLED'}

            if event.type in {'LEFTMOUSE', 'RET', 'NUMPAD_ENTER'}:
                try:
                    value = profile_transforms.accepted_profile_resize_factor(
                        self._numeric,
                        self._factor,
                    )
                except profile_transforms.ProfileTransformError as exc:
                    self.report({'WARNING'}, str(exc))
                    return {'RUNNING_MODAL'}
                if not self._apply_factor(context, value):
                    return {'RUNNING_MODAL'}
                context.workspace.status_text_set(None)
                return {'FINISHED'}

            if event.type == 'BACK_SPACE':
                self._numeric = self._numeric[:-1]
                if self._numeric:
                    try:
                        value = float(self._numeric)
                    except ValueError:
                        value = None
                    if value is not None and value > 0.0:
                        self._apply_factor(context, value)
                else:
                    self._apply_factor(context, 1.0)
                return {'RUNNING_MODAL'}

            char = CPC_OT_PlacePart._numeric_char(event)
            if char:
                if char == '-' and self._numeric:
                    return {'RUNNING_MODAL'}
                if char == '.' and '.' in self._numeric:
                    return {'RUNNING_MODAL'}
                self._numeric += char
                value = None
                if self._numeric not in {'-', '.', '-.'}:
                    try:
                        value = float(self._numeric)
                    except ValueError:
                        pass
                if value is not None and value > 0.0:
                    self._apply_factor(context, value)
                return {'RUNNING_MODAL'}

        return {'RUNNING_MODAL'}


class CPC_OT_ProfileTranslate(Operator):
    bl_idname = "cpc.profile_translate"
    bl_label = "Move CPC Profile"
    bl_description = "Use Blender Move while routing the result into CPC Offset X/Y"
    bl_options = {'INTERNAL'}

    @classmethod
    def poll(cls, context):
        return bool(
            context.mode == 'OBJECT'
            and context.area
            and context.area.type == 'VIEW_3D'
            and _selected_committed_profile(context)
        )

    def invoke(self, context, event):
        profile = _selected_committed_profile(context)
        if not profile:
            return {'CANCELLED'}
        settings = _settings(context)
        if settings.active_profile != profile:
            settings.active_profile = profile
        if not connected_transforms.begin_profile_transform(profile):
            return {'CANCELLED'}
        result = bpy.ops.transform.translate('INVOKE_DEFAULT')
        return {'FINISHED'} if 'RUNNING_MODAL' in result or 'FINISHED' in result else result


class CPC_OT_ProfileRotate(Operator):
    bl_idname = "cpc.profile_rotate"
    bl_label = "Rotate CPC Profile"
    bl_description = "Use Blender Rotate while routing the result into CPC Rotation"
    bl_options = {'INTERNAL'}

    @classmethod
    def poll(cls, context):
        return bool(
            context.mode == 'OBJECT'
            and context.area
            and context.area.type == 'VIEW_3D'
            and _selected_committed_profile(context)
        )

    def invoke(self, context, event):
        profile = _selected_committed_profile(context)
        if not profile:
            return {'CANCELLED'}
        settings = _settings(context)
        if settings.active_profile != profile:
            settings.active_profile = profile
        if not connected_transforms.begin_profile_transform(profile):
            return {'CANCELLED'}
        result = bpy.ops.transform.rotate('INVOKE_DEFAULT')
        return {'FINISHED'} if 'RUNNING_MODAL' in result or 'FINISHED' in result else result


class CPC_OT_FlipActiveProfileX(Operator):
    bl_idname = "cpc.flip_active_profile_x"
    bl_label = "Flip Profile X"
    bl_description = "Mirror the active committed profile across its local X axis; existing sweeps update live"
    bl_options = {'REGISTER', 'UNDO'}

    selected_sweep: BoolProperty(
        name="Selected Sweep",
        description="Transform the selected sweep's profile instead of the creation profile",
        default=False,
        options={'HIDDEN', 'SKIP_SAVE'},
    )

    def execute(self, context):
        profile = (geometry.sweep_profile(context.object) if self.selected_sweep
                   else _settings(context).active_profile)
        if not profile or profile.type != 'CURVE':
            self.report({'ERROR'}, "Choose an active profile first")
            return {'CANCELLED'}
        settings = _settings(context)
        state = profile_transforms.profile_placement_state(profile)
        properties.set_profile_placement_state(
            settings, context, profile, flip_x=not state["flip_x"]
        )
        return {'FINISHED'}


class CPC_OT_FlipActiveProfileY(Operator):
    bl_idname = "cpc.flip_active_profile_y"
    bl_label = "Flip Profile Y"
    bl_description = "Mirror the active committed profile across its local Y axis; existing sweeps update live"
    bl_options = {'REGISTER', 'UNDO'}

    selected_sweep: BoolProperty(
        name="Selected Sweep",
        description="Transform the selected sweep's profile instead of the creation profile",
        default=False,
        options={'HIDDEN', 'SKIP_SAVE'},
    )

    def execute(self, context):
        profile = (geometry.sweep_profile(context.object) if self.selected_sweep
                   else _settings(context).active_profile)
        if not profile or profile.type != 'CURVE':
            self.report({'ERROR'}, "Choose an active profile first")
            return {'CANCELLED'}
        settings = _settings(context)
        state = profile_transforms.profile_placement_state(profile)
        properties.set_profile_placement_state(
            settings, context, profile, flip_y=not state["flip_y"]
        )
        return {'FINISHED'}


class CPC_OT_RotateActiveProfile90(Operator):
    bl_idname = "cpc.rotate_active_profile_90"
    bl_label = "Rotate Profile 90°"
    bl_description = "Rotate the active committed profile 90 degrees around its local origin"
    bl_options = {'REGISTER', 'UNDO'}

    selected_sweep: BoolProperty(
        name="Selected Sweep",
        description="Transform the selected sweep's profile instead of the creation profile",
        default=False,
        options={'HIDDEN', 'SKIP_SAVE'},
    )

    def execute(self, context):
        profile = (geometry.sweep_profile(context.object) if self.selected_sweep
                   else _settings(context).active_profile)
        if not profile or profile.type != 'CURVE':
            self.report({'ERROR'}, "Choose an active profile first")
            return {'CANCELLED'}
        settings = _settings(context)
        state = profile_transforms.profile_placement_state(profile)
        properties.set_profile_placement_state(
            settings,
            context,
            profile,
            rotation=state["rotation"] + math.radians(90.0),
        )
        return {'FINISHED'}


class CPC_OT_ApplyProfileAdjustment(Operator):
    bl_idname = "cpc.apply_profile_adjustment"
    bl_label = "Bake Profile Adjustment"
    bl_description = "Make the currently visible live profile adjustment the new neutral baseline"
    bl_options = {'REGISTER', 'UNDO'}

    def execute(self, context):
        settings = _settings(context)
        profile = settings.active_profile
        if not profile or profile.type != 'CURVE':
            self.report({'ERROR'}, "Choose an active profile first")
            return {'CANCELLED'}

        # The adjustment fields are live; baking makes the current visible
        # result the new neutral baseline.
        properties.bake_live_profile_adjustment(settings, profile)
        profile["cpc_recipe_geometry_hash"] = user_profiles.curve_authority_hash(profile)
        _refresh_profile_dependents(context, profile)
        self.report({'INFO'}, f"Baked live adjustment for '{profile.name}'")
        return {'FINISHED'}


class CPC_OT_ConvertSweepToMesh(Operator):
    bl_idname = "cpc.convert_sweep_to_mesh"
    bl_label = "Convert Sweep to Mesh"
    bl_description = "Convert the selected curve sweep to a mesh, keeping its current evaluated shape"
    bl_options = {'REGISTER', 'UNDO'}

    @classmethod
    def poll(cls, context):
        return bool(geometry.sweep_profile(context.object))

    def execute(self, context):
        path=context.object
        # Blender convert operates on all selected objects. Isolate this sweep.
        others=[obj for obj in context.selected_objects if obj!=path]
        for obj in others: obj.select_set(False)
        try:
            result=bpy.ops.object.convert(target='MESH')
            return result
        finally:
            for obj in others: obj.select_set(True)


_KEYMAPS = []
_REPEAT_KEYMAP = None


def refresh_repeat_keymap(context=None):
    global _REPEAT_KEYMAP
    if _REPEAT_KEYMAP:
        km,kmi = _REPEAT_KEYMAP
        try:
            km.keymap_items.remove(kmi)
        except Exception:
            pass
        _REPEAT_KEYMAP = None
    context = context or bpy.context
    wm = getattr(context,"window_manager",None)
    keyconfig = getattr(wm.keyconfigs,"addon",None) if wm else None
    if keyconfig is None:
        return
    addon = context.preferences.addons.get(__package__)
    choice = getattr(addon.preferences,"repeat_shortcut","SHIFT_R") if addon else "SHIFT_R"
    if choice == 'NONE':
        return
    key,shift = {'SHIFT_R':('R',True),'SPACE':('SPACE',False),'SHIFT_SPACE':('SPACE',True)}.get(choice,('R',True))
    km = keyconfig.keymaps.new(name='Object Mode',space_type='EMPTY')
    kmi = km.keymap_items.new("cpc.repeat_along_tangent",key,'PRESS',shift=shift,head=True)
    _REPEAT_KEYMAP = (km,kmi)


_CLASSES = (
    CPC_OT_PlacePart,
    CPC_OT_PlaceArchitecturalComponent,
    CPC_OT_RepeatAlongTangent,
    CPC_OT_ComponentAssembly,
    CPC_OT_ViewportDimensionEdit,
    CPC_OT_SetEditAnchor,
    CPC_OT_AdjustPartRotation,
    CPC_OT_ReconnectTouchingEndpoints,
    CPC_OT_DrawProfile,
    CPC_OT_AddCustomBezier,
    CPC_OT_AdoptBezierPart,
    CPC_OT_DeleteLastPart,
    CPC_OT_ClearParts,
    CPC_OT_CommitProfile,
    CPC_OT_ReopenProfile,
    CPC_OT_CancelProfileEdit,
    CPC_OT_ShowParts,
    CPC_OT_UseSelectedProfile,
    CPC_OT_SaveUserProfile,
    CPC_OT_AddUserProfileCategory,
    CPC_OT_RenameUserProfileCategory,
    CPC_OT_EditUserProfileInfo,
    CPC_OT_LoadUserProfile,
    CPC_OT_DeleteUserProfile,
    CPC_OT_RefreshUserProfiles,
    CPC_OT_SweepSelectedEdges,
    CPC_OT_ApplyProfileToCurve,
    CPC_OT_ApplySweepSettings,
    CPC_OT_FixMiters,
    CPC_OT_ReadSweepSettings,
    CPC_OT_UseSweepProfile,
    CPC_OT_MakeSweepProfileIndependent,
    CPC_OT_ReverseSweepPath,
    CPC_OT_ComponentResize,
    CPC_OT_ComponentRotate,
    CPC_OT_ProfileResize,
    CPC_OT_ProfileTranslate,
    CPC_OT_ProfileRotate,
    CPC_OT_FlipActiveProfileX,
    CPC_OT_FlipActiveProfileY,
    CPC_OT_RotateActiveProfile90,
    CPC_OT_ApplyProfileAdjustment,
    CPC_OT_ConvertSweepToMesh,
)


def register():
    for cls in _CLASSES:
        bpy.utils.register_class(cls)
    refresh_repeat_keymap()

    # Object Mode E is intentionally CPC-contextual: the operator poll only
    # succeeds for a selected, placed CPC parametric part in the 3D View.
    keyconfig = getattr(bpy.context.window_manager.keyconfigs, "addon", None)
    if keyconfig is not None:
        km = keyconfig.keymaps.new(name='Object Mode', space_type='EMPTY')
        kmi = km.keymap_items.new("cpc.component_handles", 'LEFTMOUSE', 'DOUBLE_CLICK')
        _KEYMAPS.append((km, kmi))
        kmi = km.keymap_items.new("cpc.viewport_dimension_edit", 'E', 'PRESS')
        _KEYMAPS.append((km, kmi))

        # G/R remain ordinary Blender transforms for every other object. On a
        # committed CPC profile these contextual wrappers capture a fixed
        # gesture baseline before handing control to Blender. S is owned by a
        # CPC modal so Object Scale never becomes a second size authority.
        kmi = km.keymap_items.new("cpc.profile_translate", 'G', 'PRESS')
        _KEYMAPS.append((km, kmi))
        kmi = km.keymap_items.new("cpc.profile_rotate", 'R', 'PRESS')
        _KEYMAPS.append((km, kmi))
        kmi = km.keymap_items.new("cpc.component_rotate", 'R', 'PRESS')
        _KEYMAPS.append((km, kmi))
        kmi = km.keymap_items.new("cpc.profile_resize", 'S', 'PRESS')
        _KEYMAPS.append((km, kmi))
        kmi = km.keymap_items.new("cpc.component_resize", 'S', 'PRESS')
        _KEYMAPS.append((km, kmi))


def unregister():
    global _REPEAT_KEYMAP
    if _REPEAT_KEYMAP:
        km,kmi = _REPEAT_KEYMAP
        try:
            km.keymap_items.remove(kmi)
        except Exception:
            pass
        _REPEAT_KEYMAP = None
    for km, kmi in reversed(_KEYMAPS):
        try:
            km.keymap_items.remove(kmi)
        except Exception:
            pass
    _KEYMAPS.clear()

    for cls in reversed(_CLASSES):
        bpy.utils.unregister_class(cls)
