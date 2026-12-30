"""Uniform semantic placement-parameter vocabulary for CPC.

This module is intentionally Blender-independent.  Basic primitives and
Packed Architectural/Constructed Components declare which public semantic dimensions may be
edited during placement.  The modal operator consumes these descriptors
instead of special-casing recipe names and hotkeys.
"""

from dataclasses import dataclass
from typing import Mapping, Sequence


@dataclass(frozen=True)
class PlacementParameter:
    hotkey: str
    field: str
    label: str
    semantic: str
    chord_field: str = ""


HOTKEY_ORDER = ("L", "W", "H", "D", "F", "J", "K", "T", "N")


def _ordered(items: Sequence[PlacementParameter]):
    rank = {key: i for i, key in enumerate(HOTKEY_ORDER)}
    return tuple(sorted(items, key=lambda item: rank.get(item.hotkey, 999)))


def basic_parameters(primitive_id: str, *, arc_mode="ARC_DEPTH", shape_mode="CIRCLE"):
    primitive_id = str(primitive_id or "").upper()
    arc_mode = str(arc_mode or "ARC_DEPTH").upper()
    shape_mode = str(shape_mode or "CIRCLE").upper()

    if primitive_id == "LINE":
        return (PlacementParameter("L", "width", "Length", "LENGTH"),)

    if primitive_id in {"OVOLO", "CAVETTO", "TORUS"}:
        if arc_mode == "ARC_DEPTH":
            return (
                PlacementParameter("W", "width", "Chord", "WIDTH_OR_CHORD"),
                PlacementParameter("D", "arc_depth", "Arc Depth", "ARC_DEPTH"),
            )
        items = [PlacementParameter("W", "width", "Width", "WIDTH_OR_CHORD")]
        if shape_mode == "ELLIPSE":
            items.append(PlacementParameter("H", "height", "Height", "HEIGHT_OR_RISE"))
        return _ordered(items)

    if primitive_id in {"CYMA_RECTA", "CYMA_REVERSA"}:
        items = [
            PlacementParameter("W", "width", "Width", "WIDTH_OR_CHORD"),
            PlacementParameter("H", "height", "Height", "HEIGHT_OR_RISE"),
        ]
        if arc_mode == "ARC_DEPTH":
            items.append(PlacementParameter("D", "arc_depth", "Primary Arc Depth", "ARC_DEPTH"))
        return _ordered(items)

    return ()


def architectural_parameters(component_id: str, values: Mapping | None = None):
    from . import semantic_paths, architectural_recipes
    component_id = str(component_id or "").upper()
    values = dict(values or {})
    angles = (PlacementParameter("F", "start_angle", "Start Angle", "ANGLE"),
              PlacementParameter("J", "end_angle", "End Angle", "ANGLE"))
    if component_id in semantic_paths.EXTENSION_IDS:
        original=semantic_paths.WRAPPED.get(component_id,component_id)
        if original=="LINE":
            core=basic_parameters("LINE")
        else:
            core=_architectural_core_parameters(original,values)
        core=tuple(x for x in core if x.field not in {"fillet_a","fillet_b"})
        extensions=(PlacementParameter("F","fillet_a","Both Fillets" if values.get("equal_fillets",True) else "Start Fillet","MEMBER_SIZE"),
                    PlacementParameter("J","fillet_b","End Fillet","MEMBER_SIZE"))
        # F/J always enter extensions first; the existing cycle gesture
        # reaches conflicting core fields without removing their shortcuts.
        return _ordered((*extensions,*angles,*core))
    core = _architectural_core_parameters(component_id,values)
    if component_id in architectural_recipes.DIRECTIONAL_COMPONENTS:
        return _ordered((*core,*angles))
    return core


def _architectural_core_parameters(component_id: str, values: Mapping | None = None):
    component_id = str(component_id or "").upper()
    values = dict(values or {})
    arc_mode = str(values.get("arc_construction_mode", "ARC_DEPTH") or "ARC_DEPTH").upper()

    if component_id == "BEZIER_PROFILE":
        return (PlacementParameter("W","width","Chord","WIDTH_OR_CHORD"),
                PlacementParameter("D","bezier_start_x","Start X","SIGNED_LENGTH"),
                PlacementParameter("F","bezier_start_y","Start Y","SIGNED_LENGTH"),
                PlacementParameter("J","bezier_end_x","End X","SIGNED_LENGTH"),
                PlacementParameter("K","bezier_end_y","End Y","SIGNED_LENGTH"))
    if component_id == "STEP_PROFILE":
        return (
            PlacementParameter("W","step_tread","Tread","MEMBER_SIZE"),
            PlacementParameter("H","step_rise","Rise","MEMBER_SIZE"),
            PlacementParameter("N","step_count","Step Count","COUNT"),
            PlacementParameter("K","step_index","Edit Step","COUNT"),
            PlacementParameter("D","nose_projection","Nose Projection","MEMBER_SIZE"),
            PlacementParameter("F","nose_depth","Nose Depth","MEMBER_SIZE"),
        )
    if component_id == "QUIRK_BEAD":
        core = (
            PlacementParameter("W","width","Bead Chord","WIDTH_OR_CHORD"),
            PlacementParameter("D","arc_depth","Bead Projection","ARC_DEPTH"),
        )
        if values.get("equal_quirks",False):
            return core + (
                PlacementParameter("F","quirk_start_width","Quirk Width (Equal)","MEMBER_SIZE"),
                PlacementParameter("J","quirk_start_depth","Quirk Depth (Equal)","MEMBER_SIZE"),
            )
        return core + (
            PlacementParameter("F","quirk_start_width","Start Quirk Width","MEMBER_SIZE"),
            PlacementParameter("J","quirk_start_depth","Start Quirk Depth","MEMBER_SIZE"),
            PlacementParameter("H","quirk_end_width","End Quirk Width","MEMBER_SIZE"),
            PlacementParameter("T","quirk_end_depth","End Quirk Depth","MEMBER_SIZE"),
        )
    if component_id == "TORUS_PROFILE":
        component_id="OVOLO_PROFILE"
    fillet = PlacementParameter("F", "fillet_a", "Fillet", "MEMBER_SIZE")
    fillets = (
        PlacementParameter("F", "fillet_a", "Both Fillets" if values.get("equal_fillets", True) else "Start Fillet", "MEMBER_SIZE"),
        PlacementParameter("J", "fillet_b", "End Fillet", "MEMBER_SIZE"),
    )

    if component_id in {"OVOLO_FILLETS", "CAVETTO_FILLETS","OVOLO_PROFILE","CAVETTO_PROFILE"}:
        if arc_mode == "ARC_DEPTH":
            return (
                PlacementParameter("W", "width", "Chord", "WIDTH_OR_CHORD"),
                PlacementParameter("D", "arc_depth", "Arc Depth", "ARC_DEPTH"),
                *fillets,
            )
        return (
            PlacementParameter("W", "width", "Width", "WIDTH_OR_CHORD"),
            PlacementParameter("H", "height", "Height", "HEIGHT_OR_RISE"),
            *fillets,
        )

    if component_id in {"CYMA_RECTA_FILLETS", "CYMA_REVERSA_FILLETS","CYMA_RECTA_PROFILE","CYMA_REVERSA_PROFILE"}:
        items = [
            PlacementParameter("W", "width", "Width", "WIDTH_OR_CHORD"),
            PlacementParameter("H", "height", "Height", "HEIGHT_OR_RISE"),
            *fillets,
        ]
        if arc_mode == "ARC_DEPTH":
            items.append(PlacementParameter("D", "arc_depth", "Primary Arc Depth", "ARC_DEPTH"))
        return _ordered(items)

    if component_id in {"FASCIA_OVOLO_FILLET", "FASCIA_CAVETTO_FILLET"}:
        items = [
            PlacementParameter("W", "width", "Chord" if arc_mode == "ARC_DEPTH" else "Curve Width", "WIDTH_OR_CHORD"),
            PlacementParameter("H", "fascia", "Fascia", "HEIGHT_OR_RISE"),
            PlacementParameter("F", "fascia", "Start Fascia", "MEMBER_SIZE"),
            PlacementParameter("J", "fillet_a", "End Fillet", "MEMBER_SIZE"),
        ]
        if arc_mode == "ARC_DEPTH":
            items.append(PlacementParameter("D", "arc_depth", "Arc Depth", "ARC_DEPTH"))
        return _ordered(items)

    if component_id == "NOSE_COVE":
        if arc_mode == "ARC_DEPTH":
            # Repeated D cycles between the two independent depth members.
            return _ordered((
                PlacementParameter("W", "width", "Nose Chord", "WIDTH_OR_CHORD"),
                PlacementParameter("D", "arc_depth", "Nose Arc Depth", "ARC_DEPTH", "width"),
                PlacementParameter("D", "secondary_arc_depth", "Cove Arc Depth", "ARC_DEPTH", "secondary_width"),
                PlacementParameter("F", "secondary_width", "Cove Chord", "MEMBER_SIZE"),
            ))
        return (
            PlacementParameter("W", "width", "Nose Width", "WIDTH_OR_CHORD"),
            PlacementParameter("H", "secondary_height", "Cove Height", "HEIGHT_OR_RISE"),
            PlacementParameter("F", "secondary_width", "Cove Width", "MEMBER_SIZE"),
        )

    if component_id == "SIMPLE_SCOTIA":
        if arc_mode == "ARC_DEPTH":
            return (
                PlacementParameter("W", "width", "Chord", "WIDTH_OR_CHORD"),
                PlacementParameter("D", "arc_depth", "Arc Depth", "ARC_DEPTH"),
            )
        return (
            PlacementParameter("W", "width", "Width", "WIDTH_OR_CHORD"),
            PlacementParameter("H", "height", "Height", "HEIGHT_OR_RISE"),
        )

    if component_id == "CLASSICAL_SCOTIA":
        items = [
            PlacementParameter("W", "width", "Projection", "WIDTH_OR_CHORD"),
            PlacementParameter("H", "height", "Height", "HEIGHT_OR_RISE"),
        ]
        if values.get("scotia_mode") == "OPTICAL":
            items.extend((
                PlacementParameter("D", "scotia_p1_x", "P1 X", "SIGNED_LENGTH"),
                PlacementParameter("J", "scotia_p2_x", "P2 X", "SIGNED_LENGTH"),
                PlacementParameter("F", "scotia_p1_y", "P1 Y", "POINT_Y"),
                PlacementParameter("K", "scotia_p2_y", "P2 Y", "POINT_Y"),
                PlacementParameter("L", "scotia_start_tension", "Start Tension", "FACTOR"),
                PlacementParameter("T", "scotia_end_tension", "End Tension", "FACTOR"),
            ))
        return _ordered(items)

    if component_id == "CHAMFER":
        return (
            PlacementParameter("W", "width", "Run", "WIDTH_OR_CHORD"),
            PlacementParameter("H", "height", "Rise", "HEIGHT_OR_RISE"),
            PlacementParameter("F", "fillet_a", "Fillet", "MEMBER_SIZE"),
        )

    if component_id == "V_GROOVE":
        return (
            PlacementParameter("W", "width", "Width", "WIDTH_OR_CHORD"),
            PlacementParameter("H", "height", "Depth", "HEIGHT_OR_RISE"),
        )

    if component_id == "REBATE":
        return (
            PlacementParameter("W", "width", "Width", "WIDTH_OR_CHORD"),
            PlacementParameter("H", "height", "Depth", "HEIGHT_OR_RISE"),
        )

    if component_id == "SINGLE_STEP":
        return (
            PlacementParameter("W", "tread1", "Tread", "WIDTH_OR_CHORD"),
            PlacementParameter("H", "rise1", "Rise", "HEIGHT_OR_RISE"),
        )

    if component_id == "DOUBLE_STEP":
        return (
            PlacementParameter("W", "tread1", "Tread", "WIDTH_OR_CHORD"),
            PlacementParameter("H", "rise1", "Rise", "HEIGHT_OR_RISE"),
        )

    return ()


def by_hotkey_all(parameters, hotkey: str):
    hotkey = str(hotkey or "").upper()
    return tuple(item for item in parameters if item.hotkey == hotkey)


def by_hotkey(parameters, hotkey: str):
    matches = by_hotkey_all(parameters, hotkey)
    return matches[0] if matches else None


def _merged_labels(labels):
    labels = [str(label).strip() for label in labels if str(label).strip()]
    if len(labels) < 2:
        return labels[0] if labels else ""
    words = [label.split() for label in labels]
    suffix = []
    while all(parts for parts in words):
        candidate = words[0][-1]
        if not all(parts[-1] == candidate for parts in words):
            break
        suffix.insert(0, candidate)
        for parts in words:
            parts.pop()
    prefixes = [" ".join(parts).strip() for parts in words]
    if suffix and all(prefixes):
        return f"{'/'.join(prefixes)} {' '.join(suffix)}"
    return "/".join(labels)


def shortcut_text(parameters):
    groups = []
    seen = set()
    for item in parameters:
        if item.hotkey in seen:
            continue
        seen.add(item.hotkey)
        matches = by_hotkey_all(parameters, item.hotkey)
        groups.append(f"{item.hotkey} {_merged_labels([match.label for match in matches])}")
    return " • ".join(groups)
