import os
import bpy
import bmesh
from mathutils import Matrix, Vector
from . import sweep_paths


def set_curve_fill_both(curve):
    """Set full/two-sided curve fill across Blender API versions.

    Blender exposes dimension-dependent identifiers for this property. 2D
    curves use BOTH/NONE while the legacy/static enum metadata can still expose
    FULL/HALF. The runtime setter is therefore the compatibility test.
    """
    try:
        curve.fill_mode = 'BOTH'
        return 'BOTH'
    except (TypeError, ValueError):
        pass

    try:
        curve.fill_mode = 'FULL'
        return 'FULL'
    except (TypeError, ValueError):
        return curve.fill_mode


def set_sweep_caps(curve, enabled):
    """Apply CPC sweep-cap semantics to one Curve datablock.

    For 2D paths CPC owns both Blender's bevel-cap toggle and the front/back
    fill mode. Caps OFF means no 2D fill; Caps ON means both sides. 3D paths do
    not expose the same NONE/BOTH fill choices, so only use_fill_caps is
    changed there.
    """
    if curve is None:
        return None

    enabled = bool(enabled)
    curve.use_fill_caps = enabled

    if str(getattr(curve, "dimensions", "") or "") != '2D':
        return getattr(curve, "fill_mode", None)

    target = 'BOTH' if enabled else 'NONE'
    try:
        curve.fill_mode = target
        return target
    except (TypeError, ValueError):
        # Some Blender builds expose legacy/static enum identifiers even though
        # the 2D runtime UI uses None/Both. Preserve the existing mode rather
        # than guessing a semantically different 3D identifier.
        return getattr(curve, "fill_mode", None)


def is_cpc_smooth_by_angle(mod):
    """Identify a CPC-owned smoothing node modifier without probing other types."""
    if getattr(mod, "type", None) != 'NODES':
        return False
    try:
        return bool(mod.get("cpc_smooth_by_angle", False))
    except (TypeError, AttributeError):
        return False


def remove_cpc_smooth_by_angle(obj):
    """Remove only Smooth by Angle modifiers that CPC previously created."""
    if not obj:
        return 0
    removed = 0
    for mod in list(obj.modifiers):
        owned = is_cpc_smooth_by_angle(mod)
        if owned:
            obj.modifiers.remove(mod)
            removed += 1
    return removed


def _set_nodes_modifier_input(modifier, socket_name, value):
    """Set a Geometry Nodes modifier input by interface socket name."""
    group = getattr(modifier, "node_group", None)
    interface = getattr(group, "interface", None) if group else None
    items = getattr(interface, "items_tree", None) if interface else None
    if not items:
        return False
    for item in items:
        if getattr(item, "item_type", None) != 'SOCKET':
            continue
        if getattr(item, "in_out", None) != 'INPUT':
            continue
        if getattr(item, "name", "") != socket_name:
            continue
        identifier = getattr(item, "identifier", "")
        if not identifier:
            continue
        try:
            modifier[identifier] = value
            return True
        except Exception:
            return False
    return False


def update_cpc_smooth_angle(obj, angle):
    """Update the Angle input on an existing CPC-owned Smooth by Angle modifier."""
    if not obj:
        return False
    for mod in obj.modifiers:
        owned = is_cpc_smooth_by_angle(mod)
        if not owned:
            continue
        changed = _set_nodes_modifier_input(mod, "Angle", float(angle))
        if not changed:
            for identifier in ("Input_1", "Socket_1"):
                try:
                    mod[identifier] = float(angle)
                    changed = True
                    break
                except Exception:
                    pass
        try:
            mod["cpc_smooth_angle"] = float(angle)
        except Exception:
            pass
        if changed:
            obj.update_tag()
        return changed
    return False


def _find_loaded_smooth_by_angle_group():
    """Return an already loaded Smooth by Angle geometry node group, if any."""
    exact = bpy.data.node_groups.get("Smooth by Angle")
    if exact and getattr(exact, "bl_idname", "") == 'GeometryNodeTree':
        return exact
    for group in bpy.data.node_groups:
        if getattr(group, "bl_idname", "") != 'GeometryNodeTree':
            continue
        if group.name.lower().startswith("smooth by angle"):
            return group
    return None


def _smooth_by_angle_library_candidates():
    """Yield installed Blender Essentials blend files that may contain Smooth by Angle.

    Blender 5.x consolidated Geometry Nodes Essentials into
    ``datafiles/assets/nodes/geometry_nodes_essentials.blend``. Blender 4.x used
    the older per-asset ``geometry_nodes/smooth_by_angle.blend`` layout. Try
    LOCAL and SYSTEM resource roots so portable/system installs are both covered.
    """
    relpaths = (
        os.path.join("datafiles", "assets", "nodes", "geometry_nodes_essentials.blend"),
        os.path.join("datafiles", "assets", "geometry_nodes", "smooth_by_angle.blend"),
    )
    seen = set()
    for resource_type in ('LOCAL', 'SYSTEM'):
        try:
            root = bpy.utils.resource_path(resource_type)
        except Exception:
            root = ""
        if not root:
            continue
        for relpath in relpaths:
            path = os.path.normpath(os.path.join(root, relpath))
            key = os.path.normcase(path)
            if key in seen:
                continue
            seen.add(key)
            yield path


def _load_smooth_by_angle_group_direct():
    """Load Blender's bundled Smooth by Angle node group directly from Essentials."""
    group = _find_loaded_smooth_by_angle_group()
    if group is not None:
        return group, "already loaded"

    errors = []
    for filepath in _smooth_by_angle_library_candidates():
        if not os.path.isfile(filepath):
            continue
        try:
            # Direct library loading avoids depending on Asset Browser/operator
            # context. Only the requested node group is appended below.
            with bpy.data.libraries.load(filepath, link=False) as (data_from, data_to):
                available = list(getattr(data_from, "node_groups", ()))
                name = next((n for n in available if n == "Smooth by Angle"), None)
                if name is None:
                    name = next((n for n in available if n.lower().startswith("smooth by angle")), None)
                if name is None:
                    errors.append(f"not found in {filepath}")
                    continue
                data_to.node_groups = [name]
            group = _find_loaded_smooth_by_angle_group()
            if group is not None:
                return group, filepath
        except Exception as exc:
            errors.append(f"{filepath}: {exc}")

    return None, "; ".join(errors) if errors else "Essentials library file not found"


def _add_smooth_by_angle_via_operator(context, obj):
    """Fallback to Blender's asset operator using both 5.x and legacy IDs."""
    identifiers = (
        r"nodes\geometry_nodes_essentials.blend\NodeTree\Smooth by Angle",
        r"geometry_nodes\smooth_by_angle.blend\NodeTree\Smooth by Angle",
    )
    errors = []
    for identifier in identifiers:
        before = {mod.as_pointer() for mod in obj.modifiers}
        try:
            op = bpy.ops.object.modifier_add_node_group
            rna = op.get_rna_type()
            props = rna.properties
            kwargs = {
                "asset_library_type": 'ESSENTIALS',
                "asset_library_identifier": "",
                "relative_asset_identifier": identifier,
            }
            if "use_selected_objects" in props:
                kwargs["use_selected_objects"] = False

            override = {
                "object": obj,
                "active_object": obj,
                "selected_objects": [obj],
                "selected_editable_objects": [obj],
            }
            with context.temp_override(**override):
                result = op(**kwargs)
            if 'FINISHED' not in result:
                errors.append(f"{identifier}: {result}")
                continue
            created = [mod for mod in obj.modifiers if mod.as_pointer() not in before]
            candidate = next((m for m in created if m.type == 'NODES'), None)
            if candidate is not None:
                return candidate, identifier
        except Exception as exc:
            errors.append(f"{identifier}: {exc}")
    return None, "; ".join(errors)


def ensure_smooth_by_angle(context, obj, angle, enabled=True):
    """Add Blender's bundled Smooth by Angle Geometry Nodes modifier robustly.

    Blender 5.x changed the Essentials asset layout, and operator-based asset
    insertion can also depend on UI/asset-library state. CPC therefore prefers
    a direct load of Blender's bundled node group, then creates a normal NODES
    modifier. The asset operator remains a compatibility fallback.
    """
    if not obj:
        return False, "No sweep object"

    if not enabled:
        remove_cpc_smooth_by_angle(obj)
        return True, "Disabled"

    # Avoid stacking CPC-owned copies when Apply Profile is used repeatedly.
    existing = None
    for mod in obj.modifiers:
        if is_cpc_smooth_by_angle(mod):
            existing = mod
            break
    if existing is not None:
        update_cpc_smooth_angle(obj, angle)
        return True, existing.name

    # Preferred path: load/reuse Blender's bundled node group directly. This is
    # independent of the current editor context and of asynchronous asset-index
    # state, which makes it considerably more reliable from an extension.
    group, source = _load_smooth_by_angle_group_direct()
    candidate = None
    if group is not None:
        try:
            candidate = obj.modifiers.new(name="Smooth by Angle", type='NODES')
            candidate.node_group = group
        except Exception as exc:
            candidate = None
            source = f"direct modifier creation failed: {exc}"

    # Compatibility fallback for installations where the bundled file layout is
    # different from the known Blender 4.x/5.x layouts.
    if candidate is None:
        candidate, op_message = _add_smooth_by_angle_via_operator(context, obj)
        if candidate is None:
            return False, f"{source}; operator fallback: {op_message}"
        source = op_message

    try:
        candidate["cpc_smooth_by_angle"] = True
        candidate["cpc_smooth_angle"] = float(angle)
    except Exception:
        pass

    # Prefer named interface lookup. Retain known legacy identifiers as a final
    # fallback because older Smooth by Angle assets used Input_1/Socket_1.
    changed = _set_nodes_modifier_input(candidate, "Angle", float(angle))
    if not changed:
        for identifier in ("Input_1", "Socket_1"):
            try:
                candidate[identifier] = float(angle)
                changed = True
                break
            except Exception:
                pass

    try:
        candidate.show_viewport = True
        candidate.show_render = True
    except Exception:
        pass
    try:
        if candidate.node_group:
            candidate.node_group.interface_update(context)
    except Exception:
        pass
    obj.update_tag()
    try:
        context.view_layer.update()
    except Exception:
        pass
    return True, f"{candidate.name} ({source})"


def cubic_bezier(p0, p1, p2, p3, t):
    u = 1.0 - t
    return (u ** 3) * p0 + 3.0 * (u ** 2) * t * p1 + 3.0 * u * (t ** 2) * p2 + (t ** 3) * p3


def sample_curve_object_world(obj, resolution=12):
    """Return one world-space point-list per spline in a Curve object."""
    if not obj or obj.type != 'CURVE':
        return []
    result = []
    mw = obj.matrix_world

    for spline in obj.data.splines:
        pts = []
        if spline.type == 'BEZIER':
            bps = spline.bezier_points
            count = len(bps)
            if count < 2:
                continue
            span_count = count if spline.use_cyclic_u else count - 1
            for i in range(span_count):
                a = bps[i]
                b = bps[(i + 1) % count]
                for step in range(resolution):
                    if i > 0 and step == 0:
                        continue
                    t = step / float(resolution)
                    co = cubic_bezier(a.co, a.handle_right, b.handle_left, b.co, t)
                    pts.append(mw @ co)
            pts.append(mw @ bps[0 if spline.use_cyclic_u else -1].co)
        elif spline.type in {'POLY', 'NURBS'}:
            pts = [mw @ Vector(p.co[:3]) for p in spline.points]
            if spline.use_cyclic_u and pts and (pts[0] - pts[-1]).length > 1e-9:
                pts.append(pts[0].copy())
        if len(pts) >= 2:
            result.append(pts)
    return result



def bezier_splines_world(obj):
    """Return preservable world-space Bézier spline point specs for ``obj``.

    The committed-profile Bézier path deliberately accepts only open Bézier
    splines with at least two points.  Unsupported/mixed legacy geometry is
    reported to the caller so Commit can use the proven sampled fallback
    rather than silently changing topology.
    """
    if not obj or obj.type != 'CURVE':
        return None, "not a Curve object"
    if not obj.data.splines:
        return None, "contains no splines"

    mw = obj.matrix_world
    result = []
    for index, spline in enumerate(obj.data.splines):
        if spline.type != 'BEZIER':
            return None, f"spline {index + 1} is {spline.type}, not Bézier"
        if spline.use_cyclic_u:
            return None, f"spline {index + 1} is cyclic"
        if len(spline.bezier_points) < 2:
            return None, f"spline {index + 1} has fewer than two points"

        points = []
        for point_index, bp in enumerate(spline.bezier_points):
            left_type = str(bp.handle_left_type)
            right_type = str(bp.handle_right_type)
            # 0.4.6 custom Bézier adoption preserves Blender's native handle
            # semantics instead of restricting committed geometry to CPC's
            # canonical FREE/VECTOR subset. AUTO/AUTO_CLAMPED are reconstructed
            # from the same control points and neighbouring topology; ALIGNED
            # retains Blender's native alignment constraint.
            supported_handle_types = {'FREE', 'VECTOR', 'ALIGNED', 'AUTO', 'AUTO_CLAMPED'}
            if left_type not in supported_handle_types or right_type not in supported_handle_types:
                return None, (
                    f"spline {index + 1} point {point_index + 1} uses unsupported "
                    f"{left_type}/{right_type} handles"
                )
            points.append({
                "co": mw @ bp.co,
                "handle_left": mw @ bp.handle_left,
                "handle_right": mw @ bp.handle_right,
                "handle_left_type": left_type,
                "handle_right_type": right_type,
                "radius": float(bp.radius),
                "tilt": float(bp.tilt),
                "weight_softbody": float(bp.weight_softbody),
            })
        result.append(points)

    return result, ""


def serialize_custom_bezier(obj):
    """Serialize one open native Blender Bézier spline in object-local space.

    0.4.6 deliberately starts with a single-spline adoption spike. Keeping the
    geometry local to the object lets CPC move the component by its placement
    matrix without rewriting control points/handles during Maintain Connected.
    """
    if not obj or obj.type != 'CURVE':
        raise ValueError("Select a Blender Curve object")
    if len(obj.data.splines) != 1:
        raise ValueError("Custom Bézier adoption currently requires exactly one spline")

    spline = obj.data.splines[0]
    if spline.type != 'BEZIER':
        raise ValueError("Custom curve must use a Bézier spline")
    if spline.use_cyclic_u:
        raise ValueError("Custom Bézier adoption currently supports open splines only")
    if len(spline.bezier_points) < 2:
        raise ValueError("Custom Bézier needs at least two control points")

    points = []
    for bp in spline.bezier_points:
        points.append({
            "co": [float(v) for v in bp.co],
            "handle_left": [float(v) for v in bp.handle_left],
            "handle_right": [float(v) for v in bp.handle_right],
            "handle_left_type": str(bp.handle_left_type),
            "handle_right_type": str(bp.handle_right_type),
            "radius": float(bp.radius),
            "tilt": float(bp.tilt),
            "weight_softbody": float(bp.weight_softbody),
        })

    return {
        "version": 1,
        "spline_type": "BEZIER",
        "cyclic": False,
        "resolution_u": int(getattr(spline, "resolution_u", 12)),
        "curve_resolution_u": int(getattr(obj.data, "resolution_u", 12)),
        "render_resolution_u": int(getattr(obj.data, "render_resolution_u", 24)),
        "points": points,
    }


def rebase_custom_bezier_to_start(obj):
    """Move object origin to the first Bézier point without changing its shape.

    Do not assign Bézier co/handle coordinates one-by-one here. Blender's
    ALIGNED/AUTO handle rules may update the opposite handle during those RNA
    assignments and visibly distort the user's curve. Transforming the Curve
    datablock applies one rigid translation to points and handles together,
    preserving Blender's native handle relationships.
    """
    serialize_custom_bezier(obj)  # Validate before mutating anything.

    # Do not alter other objects that happen to share this Curve datablock.
    if getattr(obj.data, "users", 1) > 1:
        obj.data = obj.data.copy()

    spline = obj.data.splines[0]
    start = spline.bezier_points[0].co.copy()
    if start.length_squared <= 1.0e-20:
        return serialize_custom_bezier(obj)

    local_shift = Matrix.Translation(-start)

    transform = getattr(obj.data, "transform", None)
    if callable(transform):
        # One datablock transform keeps co + both handles moving rigidly as a
        # unit, so ALIGNED/AUTO constraints never see an intermediate state.
        transform(local_shift)
    else:
        # Compatibility fallback: temporarily FREE the handles, perform the
        # same rigid translation from a complete snapshot, then restore the
        # user's native handle types.
        snapshots = []
        for bp in spline.bezier_points:
            snapshots.append({
                "co": bp.co.copy(),
                "handle_left": bp.handle_left.copy(),
                "handle_right": bp.handle_right.copy(),
                "handle_left_type": str(bp.handle_left_type),
                "handle_right_type": str(bp.handle_right_type),
            })
            bp.handle_left_type = 'FREE'
            bp.handle_right_type = 'FREE'

        for bp, saved in zip(spline.bezier_points, snapshots):
            bp.co = saved["co"] - start
            bp.handle_left = saved["handle_left"] - start
            bp.handle_right = saved["handle_right"] - start

        for bp, saved in zip(spline.bezier_points, snapshots):
            bp.handle_left_type = saved["handle_left_type"]
            bp.handle_right_type = saved["handle_right_type"]

    # Compensate in object space so every world-space control point/handle
    # remains exactly where the user drew it. Only the component-local origin
    # changes: the first Bézier point becomes (0, 0, 0).
    obj.matrix_world = obj.matrix_world @ Matrix.Translation(start)
    obj.update_tag()

    return serialize_custom_bezier(obj)



def create_aligned_custom_bezier_seed(name, start_world, tangent_world, length, collection):
    """Create a two-point native Bézier seed aligned to a CPC endpoint tangent.

    The first control point is the CPC attachment/local origin.  The second
    point lies on the source endpoint's outward tangent.  Both points use
    explicit collinear ALIGNED handles so Blender starts from a smooth,
    predictable native Bézier without relying on AUTO handle recalculation.
    """
    start = Vector(start_world)
    tangent = Vector(tangent_world)
    tangent.z = 0.0
    if tangent.length <= 1.0e-10:
        raise ValueError("Cannot create Custom Bézier: source endpoint has no usable tangent")
    tangent.normalize()

    length = max(float(length), 1.0e-6)
    handle_length = length / 3.0

    curve = bpy.data.curves.new(name=f"{name}_Curve", type='CURVE')
    curve.dimensions = '2D'
    curve.resolution_u = 12
    curve.render_resolution_u = 24
    set_curve_fill_both(curve)

    spline = curve.splines.new('BEZIER')
    spline.bezier_points.add(1)
    spline.resolution_u = 12

    p0 = spline.bezier_points[0]
    p1 = spline.bezier_points[1]
    p0.co = (0.0, 0.0, 0.0)
    p1.co = tangent * length

    # Establish the complete collinear geometry while FREE, then enable
    # Blender's ALIGNED constraint.  Because the saved handle geometry already
    # satisfies that constraint, enabling it does not need to reshape the seed.
    for bp in (p0, p1):
        bp.handle_left_type = 'FREE'
        bp.handle_right_type = 'FREE'

    p0.handle_left = -tangent * handle_length
    p0.handle_right = tangent * handle_length
    p1.handle_left = p1.co - tangent * handle_length
    p1.handle_right = p1.co + tangent * handle_length

    for bp in (p0, p1):
        bp.handle_left_type = 'ALIGNED'
        bp.handle_right_type = 'ALIGNED'

    obj = bpy.data.objects.new(name, curve)
    collection.objects.link(obj)
    obj.matrix_world = Matrix.Translation(start)
    obj["cpc_custom_bezier"] = True
    return obj


def create_custom_bezier_part(name, spec, collection):
    """Reconstruct a CPC custom Bézier construction part from recipe-local data."""
    if not isinstance(spec, dict):
        raise ValueError("Custom Bézier recipe is invalid")
    points = spec.get("points")
    if not isinstance(points, list) or len(points) < 2:
        raise ValueError("Custom Bézier recipe has fewer than two control points")

    curve = bpy.data.curves.new(name=f"{name}_Curve", type='CURVE')
    curve.dimensions = '2D'
    curve.resolution_u = int(spec.get("curve_resolution_u", 12))
    curve.render_resolution_u = int(spec.get("render_resolution_u", 24))
    set_curve_fill_both(curve)

    spline = curve.splines.new('BEZIER')
    spline.bezier_points.add(len(points) - 1)
    spline.resolution_u = int(spec.get("resolution_u", 12))

    # Coordinates first, then native handle types. This mirrors CPC's existing
    # Bézier writer while allowing Blender to re-establish AUTO/ALIGNED rules.
    for bp, point in zip(spline.bezier_points, points):
        bp.co = point.get("co", (0.0, 0.0, 0.0))
        bp.handle_left = point.get("handle_left", point.get("co", (0.0, 0.0, 0.0)))
        bp.handle_right = point.get("handle_right", point.get("co", (0.0, 0.0, 0.0)))
        bp.radius = float(point.get("radius", 1.0))
        bp.tilt = float(point.get("tilt", 0.0))
        bp.weight_softbody = float(point.get("weight_softbody", 0.0))

    for bp, point in zip(spline.bezier_points, points):
        bp.handle_left_type = str(point.get("handle_left_type", "FREE"))
        bp.handle_right_type = str(point.get("handle_right_type", "FREE"))

    obj = bpy.data.objects.new(name, curve)
    collection.objects.link(obj)
    obj["cpc_custom_bezier"] = True
    return obj


def _reverse_bezier_points(points):
    """Reverse a Bézier point sequence while preserving each side's handles."""
    reversed_points = []
    for point in reversed(points):
        reversed_points.append({
            "co": point["co"].copy(),
            "handle_left": point["handle_right"].copy(),
            "handle_right": point["handle_left"].copy(),
            "handle_left_type": point["handle_right_type"],
            "handle_right_type": point["handle_left_type"],
            "radius": point.get("radius", 1.0),
            "tilt": point.get("tilt", 0.0),
            "weight_softbody": point.get("weight_softbody", 0.0),
        })
    return reversed_points


def _merge_bezier_junction(left, right):
    """Merge touching endpoints without losing either segment's handle vector.

    A tiny positional mismatch can exist because older/custom parts may only be
    within merge tolerance.  The shared committed point is placed at the
    midpoint and each retained handle is translated by the same endpoint delta,
    preserving its tangent vector and local cubic construction.
    """
    co = (left["co"] + right["co"]) * 0.5
    left_delta = co - left["co"]
    right_delta = co - right["co"]
    return {
        "co": co,
        "handle_left": left["handle_left"] + left_delta,
        "handle_right": right["handle_right"] + right_delta,
        "handle_left_type": left["handle_left_type"],
        "handle_right_type": right["handle_right_type"],
        "radius": (float(left.get("radius", 1.0)) + float(right.get("radius", 1.0))) * 0.5,
        "tilt": (float(left.get("tilt", 0.0)) + float(right.get("tilt", 0.0))) * 0.5,
        "weight_softbody": (
            float(left.get("weight_softbody", 0.0)) + float(right.get("weight_softbody", 0.0))
        ) * 0.5,
    }


def stitch_bezier_splines(splines, tolerance):
    """Stitch open Bézier splines by touching endpoints.

    Each input spline may be reversed.  At a join, the two coincident endpoint
    records become one Blender Bézier point: the incoming left handle is kept
    from the preceding spline and the outgoing right handle from the following
    spline.  This is the key operation that lets CPC preserve straight/curve
    side semantics at architectural component junctions.
    """
    pending = [list(points) for points in splines if len(points) >= 2]
    chains = []

    while pending:
        chain = pending.pop(0)
        changed = True
        while changed and pending:
            changed = False
            best = None
            for idx, seg in enumerate(pending):
                tests = (
                    ((chain[-1]["co"] - seg[0]["co"]).length, 'APPEND', False),
                    ((chain[-1]["co"] - seg[-1]["co"]).length, 'APPEND', True),
                    ((chain[0]["co"] - seg[-1]["co"]).length, 'PREPEND', False),
                    ((chain[0]["co"] - seg[0]["co"]).length, 'PREPEND', True),
                )
                local_best = min(tests, key=lambda item: item[0])
                if best is None or local_best[0] < best[0]:
                    best = (local_best[0], idx, local_best[1], local_best[2])

            if best and best[0] <= tolerance:
                _dist, idx, mode, reverse = best
                seg = pending.pop(idx)
                if reverse:
                    seg = _reverse_bezier_points(seg)

                if mode == 'APPEND':
                    chain[-1] = _merge_bezier_junction(chain[-1], seg[0])
                    chain.extend(seg[1:])
                else:
                    merged = _merge_bezier_junction(seg[-1], chain[0])
                    chain = seg[:-1] + [merged] + chain[1:]
                changed = True

        chains.append(chain)

    return chains


def _dedupe_adjacent(points, eps=1e-9):
    if not points:
        return []
    result = [points[0]]
    for p in points[1:]:
        if (p - result[-1]).length > eps:
            result.append(p)
    return result


def stitch_segments(segments, tolerance):
    """Stitch sampled line segments by nearest touching endpoints.

    Returns a list of continuous chains. Each input segment can be reversed.
    """
    pending = [list(seg) for seg in segments if len(seg) >= 2]
    chains = []

    while pending:
        chain = pending.pop(0)
        changed = True
        while changed and pending:
            changed = False
            best = None
            for idx, seg in enumerate(pending):
                tests = (
                    ((chain[-1] - seg[0]).length, 'APPEND', False),
                    ((chain[-1] - seg[-1]).length, 'APPEND', True),
                    ((chain[0] - seg[-1]).length, 'PREPEND', False),
                    ((chain[0] - seg[0]).length, 'PREPEND', True),
                )
                local_best = min(tests, key=lambda x: x[0])
                if best is None or local_best[0] < best[0]:
                    best = (local_best[0], idx, local_best[1], local_best[2])

            if best and best[0] <= tolerance:
                _dist, idx, mode, reverse = best
                seg = pending.pop(idx)
                if reverse:
                    seg.reverse()
                if mode == 'APPEND':
                    chain.extend(seg[1:])
                else:
                    chain = seg[:-1] + chain
                changed = True

        chains.append(_dedupe_adjacent(chain))

    return chains


def create_profile_curve(name, chains, anchor_world, collection):
    curve = bpy.data.curves.new(name=f"{name}_Curve", type='CURVE')
    curve.dimensions = '2D'
    curve.resolution_u = 12
    curve.render_resolution_u = 24
    set_curve_fill_both(curve)

    for chain in chains:
        if len(chain) < 2:
            continue
        spline = curve.splines.new('POLY')
        spline.points.add(len(chain) - 1)
        for p, world_co in zip(spline.points, chain):
            local = world_co - anchor_world
            p.co = (local.x, local.y, 0.0, 1.0)

    obj = bpy.data.objects.new(name, curve)
    obj.location = (0.0, 0.0, 0.0)
    obj["cpc_profile"] = True
    obj["cpc_anchor_world"] = tuple(anchor_world)
    collection.objects.link(obj)
    return obj



def create_profile_curve_bezier(name, chains, anchor_world, collection):
    """Create a committed 2D profile while retaining Bézier points/handles."""
    curve = bpy.data.curves.new(name=f"{name}_Curve", type='CURVE')
    curve.dimensions = '2D'
    curve.resolution_u = 12
    curve.render_resolution_u = 24
    set_curve_fill_both(curve)

    for chain in chains:
        if len(chain) < 2:
            continue
        spline = curve.splines.new('BEZIER')
        spline.bezier_points.add(len(chain) - 1)

        # Write coordinates/handles first.  Final handle types are assigned in a
        # second pass, matching CPC's primitive writer and avoiding transient
        # AUTO/VECTOR recalculation while the geometry is incomplete.
        for bp, spec in zip(spline.bezier_points, chain):
            co = spec["co"] - anchor_world
            hl = spec["handle_left"] - anchor_world
            hr = spec["handle_right"] - anchor_world
            bp.co = (co.x, co.y, 0.0)
            bp.handle_left = (hl.x, hl.y, 0.0)
            bp.handle_right = (hr.x, hr.y, 0.0)
            bp.radius = float(spec.get("radius", 1.0))
            bp.tilt = float(spec.get("tilt", 0.0))
            bp.weight_softbody = float(spec.get("weight_softbody", 0.0))

        for bp, spec in zip(spline.bezier_points, chain):
            bp.handle_left_type = spec["handle_left_type"]
            bp.handle_right_type = spec["handle_right_type"]

    obj = bpy.data.objects.new(name, curve)
    obj.location = (0.0, 0.0, 0.0)
    obj["cpc_profile"] = True
    obj["cpc_anchor_world"] = tuple(anchor_world)
    collection.objects.link(obj)
    return obj


def selected_edge_paths_world(mesh_obj, *, include_cyclic=False):
    """Extract deterministic paths; preserve closure from topology, not proximity."""
    if not mesh_obj or mesh_obj.type != 'MESH' or mesh_obj.mode != 'EDIT':
        return ([],[]) if include_cyclic else []
    bm=bmesh.from_edit_mesh(mesh_obj.data)
    bm.verts.index_update()
    bm.verts.ensure_lookup_table()
    edges=[tuple(v.index for v in e.verts) for e in bm.edges if e.select and not e.hide]
    paths=[];flags=[]
    for indices,closed in sweep_paths.edge_chains(edges):
        coords=[mesh_obj.matrix_world @ bm.verts[i].co for i in indices]
        paths.append(coords)
        flags.append(closed)
    if include_cyclic:
        return paths,flags
    # Legacy caller contract: repeated first point on closed paths.
    return [path+[path[0]] if closed else path for path,closed in zip(paths,flags)]


def _horizontal_planar_z(world_paths, tolerance=1.0e-5):
    points = [co for path in world_paths for co in path]
    if not points:
        return None
    zs = [co.z for co in points]
    z_min, z_max = min(zs), max(zs)
    if (z_max - z_min) <= tolerance:
        return sum(zs) / len(zs)
    return None


def _add_vector_bezier_spline(curve, coords, cyclic=False):
    """Create exact straight path segments with visible VECTOR handles."""
    if len(coords) < 2:
        return None
    spline = curve.splines.new('BEZIER')
    spline.bezier_points.add(len(coords) - 1)
    for bp, co in zip(spline.bezier_points, coords):
        bp.co = co
    # Set handle types after coordinates so Blender owns the exact vector
    # construction at corners/endpoints.
    for bp in spline.bezier_points:
        bp.handle_left_type = 'VECTOR'
        bp.handle_right_type = 'VECTOR'
    spline.use_cyclic_u = cyclic
    return spline


def clean_run(points, closed):
    """Drop intermediate samples on straight runs only. Preserve turns and ends."""
    def redundant(a,b,c):
        u,v=b-a,c-b
        if u.dot(v)<=0:return False
        cross=u.cross(v).length
        return cross<=1.e-5*u.length*v.length and cross<=1.e-6*(c-a).length
    result=[]
    for p in points:
        if result and (p-result[-1]).length<=1.e-9:continue
        while len(result)>1 and redundant(result[-2],result[-1],p):
            result.pop()
        result.append(p)
    if closed:
        if len(result)>1 and (result[-1]-result[0]).length<=1.e-9:result.pop()
        while len(result)>3:
            if redundant(result[-2],result[-1],result[0]):result.pop()
            elif redundant(result[-1],result[0],result[1]):result.pop(0)
            else:break
    return result


def section_frame(paths, tolerance=1.e-6):
    """An orthonormal local XY plane for Blender's native 2D miter solver."""
    pts=[p for run in paths for p in run]
    a=pts[0]
    if max(abs(q.z-a.z) for q in pts)<=tolerance:return Matrix.Identity(3)
    u=max((p-a for p in pts),key=lambda v:v.length_squared)
    if u.length<1.e-8:return None
    u.normalize()
    n=max((u.cross(p-a) for p in pts),key=lambda v:v.length_squared)
    if n.length<1.e-7:return None
    n.normalize()
    if any(abs(n.dot(p-a))>tolerance for p in pts):return None
    # Stable facing for either traversal. XZ walls use -Y, YZ walls +X.
    axis=max((2,1,0),key=lambda i:abs(n[i]))
    if n[axis]*(-1 if axis==1 else 1)<0:n.negate()
    ref=Vector((0,1,0)) if axis==0 else Vector((1,0,0))
    y=n.cross(ref).normalized()
    return Matrix((y.cross(n),y,n)).transposed()


def write_runs(curve, paths, flags, origin, basis):
    inv=basis.transposed()
    for run,closed in zip(paths,flags):
        local=[inv @ (p-origin) for p in run]
        if curve.dimensions=='2D':
            for p in local:p.z=0.
        sp=_add_vector_bezier_spline(curve,local,cyclic=closed)
        sp.resolution_u=curve.resolution_u
        for bp in sp.bezier_points:bp.radius=1.


def fix_miters(obj):
    """Rebuild a selected straight-edged sweep without touching its source mesh."""
    if not sweep_profile(obj) or not is_sweep_target(obj):
        raise ValueError("Select an editable CPC sweep")
    old=obj.data
    if old.shape_keys or old.animation_data or obj.constraints or obj.animation_data or obj.children:
        raise ValueError("Use a static sweep without shape keys, children or constraints")
    if old.taper_object:raise ValueError("Remove the custom taper first")
    world=obj.matrix_world.copy()
    if not world.to_3x3().is_orthogonal or any(abs(v-1)>1.e-5 for v in world.to_scale()) or world.determinant()<0:
        raise ValueError("Apply sweep scale before fixing miters")
    paths=[];flags=[]
    for sp in old.splines:
        if sp.type not in {'BEZIER','POLY'}:raise ValueError("Choose a poly or Bézier edge sweep")
        points=sp.bezier_points if sp.type=='BEZIER' else sp.points
        if any(abs(p.tilt)>1.e-5 or abs(p.radius-1)>1.e-5 for p in points):
            raise ValueError("Custom tilt or radius detected. Reset these first to keep uniform thickness")
        flags.append(sp.use_cyclic_u)
        paths.append(clean_run([p.co.to_3d().copy() for p in points],flags[-1]))
    sweep_paths.validate_paths(paths,flags)
    basis=section_frame(paths)
    if basis is None:
        if len(paths)==1 and len(paths[0])==2:
            basis=Matrix.Identity(3)
        else:raise ValueError("Sweep edges must share a plane. Split nonplanar runs into separate sweeps")
    origin=paths[0][0].copy()
    # Keep the local origin wherever it is already on the plane.
    normal=basis.col[2]
    origin=normal*origin.dot(normal)
    data=old.copy()
    try:
        data.splines.clear()
        data.dimensions='3D' if len(paths)==1 and len(paths[0])==2 and abs((paths[0][1]-paths[0][0]).z)>1.e-6 else '2D'
        set_sweep_caps(data,old.use_fill_caps)
        write_runs(data,paths,flags,origin,basis)
        for src,dst in zip(old.splines,data.splines):
            dst.material_index=src.material_index
            dst.use_smooth=src.use_smooth
        obj.data=data
        obj.matrix_world=world @ Matrix.Translation(origin) @ basis.to_4x4()
        obj["cpc_path_mode"]=data.dimensions
        data.update_tag()
    except Exception:
        obj.data=old
        obj.matrix_world=world
        if not data.users:bpy.data.curves.remove(data)
        raise
    if not old.users:bpy.data.curves.remove(old)


def create_sweep_path(
    name, world_paths, profile_obj, collection, resolution=4,
    twist_mode='MINIMUM', fill_caps=False, path_mode='AUTO',
    planar_tolerance=1.0e-5, cyclic_flags=None,
):
    validate_bevel_profile(profile_obj)
    # The legacy API accepts a repeated terminal coordinate; new edge
    # extraction provides explicit topology flags to distinguish coincident ends.
    paths=[list(path) for path in world_paths]
    if cyclic_flags is None:
        cyclic_flags=[len(p)>=3 and (p[0]-p[-1]).length<1e-7 for p in paths]
        paths=[p[:-1] if flag else p for p,flag in zip(paths,cyclic_flags)]
    flags=list(cyclic_flags)
    if len(paths)!=len(flags):raise ValueError("Missing path information")
    paths=[clean_run([Vector(p) for p in run],closed) for run,closed in zip(paths,flags)]
    mode,origin=sweep_paths.validate_paths(paths,flags,path_mode,planar_tolerance)
    origin=Vector(origin)
    basis=Matrix.Identity(3)
    if path_mode=='AUTO' and mode=='3D':
        frame=section_frame(paths)
        if frame is not None:
            basis=frame
            mode='2D'
    curve=bpy.data.curves.new(name=f"{name}_Curve",type='CURVE')
    obj=None
    try:
        curve.dimensions=mode
        curve.resolution_u=resolution
        curve.render_resolution_u=max(resolution,8)
        curve.bevel_mode='OBJECT'
        curve.bevel_object=profile_obj
        if mode=='3D': curve.twist_mode=twist_mode
        set_sweep_caps(curve,fill_caps)
        write_runs(curve,paths,flags,origin,basis)
        obj=bpy.data.objects.new(name,curve)
        obj.matrix_world=Matrix.Translation(origin) @ basis.to_4x4()
        obj["cpc_sweep"]=True
        obj["cpc_profile_name"]=profile_obj.name
        obj["cpc_path_mode"]=mode
        collection.objects.link(obj)
        return obj
    except Exception:
        if obj is not None: bpy.data.objects.remove(obj,do_unlink=True)
        if curve.users==0: bpy.data.curves.remove(curve)
        raise


def is_sweep_target(obj):
    return bool(obj and obj.type=='CURVE' and not obj.get("cpc_profile")
                and not obj.get("cpc_part") and not obj.get("cpc_preview")
                and obj.mode=='OBJECT' and obj.data.splines
                and not obj.library and not obj.data.library)


def sweep_profile(obj):
    if not is_sweep_target(obj): return None
    profile=getattr(obj.data,"bevel_object",None)
    return profile if profile and profile.get("cpc_profile") else None


def profile_users(profile):
    if not profile: return []
    return [obj for obj in bpy.data.objects if obj.type=='CURVE'
            and obj!=profile and getattr(obj.data,"bevel_object",None)==profile]


def validate_existing_path_mode(curve,mode,tolerance=1e-5):
    if mode not in {'AUTO','2D','3D'}: raise ValueError("Unknown path mode")
    if mode=='2D' and curve.dimensions!='2D':
        for spline in curve.splines:
            coords=(co for bp in spline.bezier_points for co in (bp.co,bp.handle_left,bp.handle_right)) if spline.type=='BEZIER' else (pt.co for pt in spline.points)
            if any(abs(co.z)>tolerance for co in coords):
                raise ValueError("2D would flatten this curve's local Z geometry; choose Auto or 3D")


def validate_bevel_profile(profile):
    if not profile or profile.type!='CURVE' or not profile.get("cpc_profile") or not profile.data.splines:
        raise ValueError("Choose a usable committed CPC profile")
    if profile.data.bevel_object is not None:
        raise ValueError("Profile cannot itself be a beveled path")


def apply_sweep_settings(path,settings,profile):
    """Stage data edits and isolate linked paths; keep the object and modifiers."""
    if not is_sweep_target(path) or path==profile:
        raise ValueError("Select an ordinary path and a committed CPC profile")
    validate_bevel_profile(profile)
    validate_existing_path_mode(path.data,settings.sweep_path_mode)
    old=path.data
    data=old.copy()
    try:
        if settings.sweep_path_mode!='AUTO': data.dimensions=settings.sweep_path_mode
        data.bevel_mode='OBJECT'
        data.bevel_object=profile
        data.resolution_u=settings.path_resolution
        data.render_resolution_u=max(settings.path_resolution,8)
        set_sweep_caps(data,settings.fill_caps)
        if data.dimensions=='3D': data.twist_mode=settings.twist_mode
        path.data=data
    except Exception:
        if data.users==0: bpy.data.curves.remove(data)
        raise
    if old.users==0: bpy.data.curves.remove(old)
    path["cpc_sweep"]=True
    path["cpc_profile_name"]=profile.name
    path["cpc_path_mode"]=data.dimensions
    data.update_tag()
    path.update_tag()
    return data
