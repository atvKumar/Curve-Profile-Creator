"""Explicit CPC construction assembly. Matrices remain recipe authority.

Only open placed construction parts are operated on; no committed profile or
sweep is duplicated. Reflection is in the construction XY plane. External
junctions are never silently copied or moved.
"""
from collections import defaultdict
import uuid
from mathutils import Matrix, Vector
import bpy

from . import architectural_components, connected_transforms, junctions, library


def selection(selected, active, allowed):
    """Expand each selected packed member to its full component, once."""
    allowed = set(allowed)
    if active not in allowed or not junctions.reconnect_eligible(active):
        raise ValueError("Select a placed CPC component in the active Build/Edit session")
    parts = set()
    for obj in selected:
        if not junctions.reconnect_eligible(obj):
            continue
        pack = architectural_components.instance_parts(obj) if obj.get("cpc_arch_instance_id") else [obj]
        if not pack or any(p not in allowed or not junctions.reconnect_eligible(p) for p in pack):
            raise ValueError("Selection contains a component outside the active session")
        parts.update(pack)
    if active not in parts:
        raise ValueError("The active CPC component must be selected")
    result = sorted(parts, key=lambda p: (int(p.get("cpc_seq", 0)), p.name))
    if any(p.parent or len(p.constraints) or len(p.data.splines) != 1
           or p.data.splines[0].use_cyclic_u for p in result):
        raise ValueError("Assembly requires open, unparented CPC construction parts")
    ids = [str(p.get("cpc_component_id", "")) for p in result]
    if not all(ids) or len(set(ids)) != len(ids):
        raise ValueError("Assembly requires unique CPC component identifiers")
    return result


def anchor(active):
    """The active part's Edit Anchor; packed selection uses its group end."""
    endpoint = int(bool(active.get("cpc_anchor_index", 0)))
    if active.get("cpc_arch_instance_id"):
        parts = architectural_components.instance_parts(active)
        active = parts[-1] if endpoint else parts[0]
    return active, endpoint


def reflection(pivot, axis):
    if axis not in {"X", "Y"}:
        raise ValueError("Choose construction X or Y")
    diagonal = (-1., 1., 1., 1.) if axis == "X" else (1., -1., 1., 1.)
    return Matrix.Translation(pivot) @ Matrix.Diagonal(diagonal) @ Matrix.Translation(-pivot)


def _external_links(parts, all_parts):
    selected = set(parts)
    members = junctions.members_map(all_parts)
    selected_ids = {str(obj.get("cpc_component_id", "")) for obj in parts}
    for obj in parts:
        for end in (0, 1):
            ident = junctions.endpoint_id(obj, end)
            if ident and any(other not in selected for other, _ in members.get(ident, ())):
                yield "JUNCTION", obj, end
            hosted = junctions.hosted_attachment(obj, end)
            if hosted and hosted["host_component_id"] not in selected_ids:
                yield "HOSTED", obj, end
        for guest, end, _ in junctions.hosted_children(obj, all_parts):
            if guest not in selected:
                yield "GUEST", guest, end


def detach(parts, all_parts):
    """Explicitly remove only links crossing the selected group boundary."""
    links = list(_external_links(parts, all_parts))
    for kind, obj, end in links:
        if kind == "JUNCTION":
            junctions.clear_endpoint(obj, end)
        else:
            junctions.clear_hosted_attachment(obj, end)
    return len(links)


def _set_rotation(obj, value):
    if not obj.get("cpc_parametric"):
        return
    guarded = bool(obj.get("_cpc_part_transform_initializing", False))
    obj["_cpc_part_transform_initializing"] = True
    try:
        obj.cpc_part_rotation = value
        obj["cpc_part_rotation_saved"] = value
        obj["cpc_part_rotation_applied"] = value
    finally:
        obj["_cpc_part_transform_initializing"] = guarded


def _apply_transform(context, parts, transform, *, reflected=False):
    previous = [(p, p.matrix_world.copy(), float(getattr(p, "cpc_part_rotation", 0.))) for p in parts]
    try:
        for obj, matrix, rotation in previous:
            obj.matrix_world = transform @ matrix
            if reflected:
                # A world-plane reflection conjugates R(a) to R(-a).
                _set_rotation(obj, -rotation)
            obj.update_tag()
        connected_transforms.sync_objects(parts)
        context.view_layer.update()
        connected_transforms.sync_objects(parts)
    except Exception:
        for obj, matrix, rotation in previous:
            obj.matrix_world = matrix
            _set_rotation(obj, rotation)
            obj.update_tag()
        connected_transforms.sync_objects(parts)
        context.view_layer.update()
        raise


def flip(context, parts, pivot_end, axis, all_parts):
    for kind, obj, end in _external_links(parts, all_parts):
        if kind == "GUEST" or (obj, end) != pivot_end:
            raise ValueError("Detach the moving-side external connections before flipping")
    obj, end = pivot_end
    _apply_transform(context, parts, reflection(library.object_endpoint_world(obj, end), axis), reflected=True)


def snap_cursor(context, parts, pivot_end, all_parts, tolerance):
    if any(_external_links(parts, all_parts)):
        raise ValueError("Detach external connections before moving to cursor")
    obj, end = pivot_end
    pivot = library.object_endpoint_world(obj, end)
    target = context.scene.cursor.location.copy()
    if abs(target.z - pivot.z) > tolerance:
        raise ValueError("Cursor is not on the selected construction plane")
    delta = target - pivot
    delta.z = 0.0
    _apply_transform(context, parts, Matrix.Translation(delta))


def _remove_clones(clones):
    for clone in reversed(clones):
        data = clone.data
        bpy.data.objects.remove(clone, do_unlink=True)
        if data.users == 0:
            bpy.data.curves.remove(data)


def duplicate(context, parts, all_parts, transform=None, *, reflected=False):
    """Independent data, IDs, internal junctions and optional internal hosts."""
    coll = library.ensure_builder_collection(context.scene)
    transform = Matrix.Identity(4) if transform is None else transform
    seq = max((int(p.get("cpc_seq", 0)) for p in all_parts), default=0) + 1
    clones = []
    by_source = {}
    by_id = {}
    instances = {}
    members = junctions.members_map(parts)
    internal = {ident: junctions.new_id() for ident, ends in members.items() if len(ends) > 1}
    try:
        for i, source in enumerate(parts):
            clone = source.copy()
            clones.append(clone)
            clone.data = source.data.copy()
            coll.objects.link(clone)
            clone.matrix_world = transform @ source.matrix_world
            clone["cpc_component_id"] = f"cpc-{uuid.uuid4()}"
            clone["cpc_seq"] = seq+i
            clone["cpc_preview"] = False
            instance = str(source.get("cpc_arch_instance_id", ""))
            if instance:
                clone["cpc_arch_instance_id"] = instances.setdefault(instance, f"arch-{uuid.uuid4()}")
            junctions.clear_object(clone)
            if reflected:
                _set_rotation(clone, -float(getattr(source, "cpc_part_rotation", 0.)))
            by_source[source] = clone
            by_id[str(source["cpc_component_id"])] = clone
        for source, clone in by_source.items():
            for end in (0, 1):
                ident = junctions.endpoint_id(source, end)
                if ident in internal:
                    junctions.set_endpoint_id(clone, end, internal[ident])
                hosted = junctions.hosted_attachment(source, end)
                if hosted and hosted["host_component_id"] in by_id:
                    host = by_id[hosted["host_component_id"]]
                    junctions.set_hosted_attachment(clone, end, host, kind=hosted["kind"], fraction=hosted["fraction"])
        connected_transforms.sync_objects(clones)
        context.view_layer.update()
        connected_transforms.sync_objects(clones)
        return by_source
    except Exception:
        _remove_clones(clones)
        raise


def _validate_mirror_chain(parts, pivot_end, all_parts, tolerance):
    selected = set(parts)
    members = junctions.members_map(parts)
    outside = junctions.members_map(all_parts)
    adjacency = defaultdict(set)
    boundary = []
    for obj in parts:
        for end in (0, 1):
            if junctions.hosted_attachment(obj, end):
                raise ValueError("Mirror requires an open endpoint-connected chain, not hosted branches")
            ident = junctions.endpoint_id(obj, end)
            group = members.get(ident, ()) if ident else ()
            if len(group) <= 1:
                boundary.append((obj, end))
                continue
            if len(group) != 2 or len(outside.get(ident, ())) != 2:
                raise ValueError("Mirror does not accept branched junctions")
            other, other_end = next(pair for pair in group if pair != (obj,end))
            if other == obj or (library.object_endpoint_world(obj,end) - library.object_endpoint_world(other,other_end)).length > tolerance:
                raise ValueError("Mirror requires coincident internal junctions; reconnect first")
            adjacency[obj].add(other)
    if len(boundary) != 2 or pivot_end not in boundary:
        raise ValueError("Choose the Start or End anchor at a boundary of an open selected chain")
    root, root_end = pivot_end
    ident = junctions.endpoint_id(root, root_end)
    if ident and any(p != root or e != root_end for p,e in outside.get(ident, ())):
        raise ValueError("The mirror anchor is already attached; choose the free end")
    seen = set()
    pending = [root]
    while pending:
        obj = pending.pop()
        if obj not in seen:
            seen.add(obj)
            pending.extend(adjacency[obj] - seen)
    if seen != selected:
        raise ValueError("Mirror requires one connected chain; reconnect selected endpoints first")
    z = library.object_endpoint_world(root, root_end).z
    if any(abs(library.object_endpoint_world(obj,end).z-z) > tolerance for obj in parts for end in (0,1)):
        raise ValueError("Mirror requires a planar XY chain")


def mirror(context, parts, pivot_end, axis, all_parts, tolerance):
    _validate_mirror_chain(parts, pivot_end, all_parts, tolerance)
    root, end = pivot_end
    transform = reflection(library.object_endpoint_world(root, end), axis)
    copies = duplicate(context, parts, all_parts, transform, reflected=True)
    old_id = junctions.endpoint_id(root, end)
    try:
        junctions.connect_endpoints(root, end, copies[root], end, objects=[root,copies[root]])
    except Exception:
        junctions.set_endpoint_id(root, end, old_id)
        _remove_clones(list(copies.values()))
        raise
    return copies
