"""Pure recipe definitions for CPC packed components.

This module has no Blender dependency. Architectural Components use semantic
recipes over the primitive registry, while Constructed Shapes delegate their
line-heavy canonical point chains to :mod:`constructed_shapes`. Named roles do
not automatically become new geometry kernels.
"""

from dataclasses import dataclass
import math
from typing import Dict, List, Tuple

from . import compound_geometry, constructed_shapes, primitive_geometry, scotia_geometry, semantic_paths


@dataclass(frozen=True)
class RecipePart:
    primitive_id: str
    role: str
    parameters: Dict[str, float | str]
    turn: float = 0.0  # deliberate tangent break relative to aligned predecessor


@dataclass(frozen=True)
class LaidOutPart:
    part: RecipePart
    geometry: primitive_geometry.PrimitiveGeometry
    translation: Tuple[float, float]
    rotation: float


ARCHITECTURAL_COMPONENT_ITEMS = (
    ('OVOLO_FILLETS', "Ovolo + Fillets", "Convex ovolo bounded by architectural fillets"),
    ('CAVETTO_FILLETS', "Cavetto + Fillets", "Concave cove bounded by architectural fillets"),
    ('CYMA_RECTA_FILLETS', "Cyma Recta + Fillets", "Crowning ogee bounded by fillets"),
    ('CYMA_REVERSA_FILLETS', "Cyma Reversa + Fillets", "Reverse ogee bounded by fillets"),
    ('FASCIA_OVOLO_FILLET', "Fascia + Ovolo + Fillet", "Flat fascia flowing into an ovolo and terminating fillet"),
    ('FASCIA_CAVETTO_FILLET', "Fascia + Cavetto + Fillet", "Flat fascia flowing into a cavetto and terminating fillet"),
    ('NOSE_COVE', "Nose + Cove", "Half-round nose joined to a concave cove"),
    ('SIMPLE_SCOTIA', "Simple Scotia", "Practical deep concave scotia using the CPC cavetto kernel"),
    ('CLASSICAL_SCOTIA', "Scotia", "Classical two-radius or Compound Optical C2 hollow"),
) + semantic_paths.ITEMS

# Existing packed IDs remain stable until the catalogue/data migration.
DIRECTIONAL_COMPONENTS = frozenset({
    'OVOLO_FILLETS', 'CAVETTO_FILLETS',
    'CYMA_RECTA_FILLETS', 'CYMA_REVERSA_FILLETS',
    'FASCIA_OVOLO_FILLET', 'FASCIA_CAVETTO_FILLET',
}) | semantic_paths.EXTENSION_IDS
EXTENSION_DIRECTION_ITEMS = (
    ('NEG_X', "-X / Left", "Extend away from the core towards local negative X"),
    ('POS_X', "+X / Right", "Extend away from the core towards local positive X"),
    ('POS_Y', "+Y / Up", "Extend away from the core towards local positive Y"),
    ('NEG_Y', "-Y / Down", "Extend away from the core towards local negative Y"),
    ('TANGENT', "Tangent", "Continue the endpoint tangent outwards"),
    ('CUSTOM', "Custom Angle", "Outward direction measured from local positive X"),
)
_DIRECTIONS = frozenset(item[0] for item in EXTENSION_DIRECTION_ITEMS)
FILLET_PAIR_COMPONENTS = frozenset({
    'OVOLO_FILLETS', 'CAVETTO_FILLETS', 'CYMA_RECTA_FILLETS', 'CYMA_REVERSA_FILLETS',
}) | semantic_paths.EXTENSION_IDS
# Cycle in angular order so each press turns the extension by a quarter turn,
# followed by the geometry-derived tangent mode. Custom angles are edited through the F/J semantic fields.
DIRECTION_CYCLE = ("NEG_X", "POS_Y", "POS_X", "NEG_Y", "TANGENT")
DIRECTION_LABELS = {"NEG_X": "-X", "POS_X": "+X", "POS_Y": "+Y",
                    "NEG_Y": "-Y", "TANGENT": "Tangent", "CUSTOM": "Custom"}


def cycle_extension_direction(current, reverse=False):
    try:
        index = DIRECTION_CYCLE.index(current)
    except ValueError:
        return DIRECTION_CYCLE[-1 if reverse else 0]
    return DIRECTION_CYCLE[(index + (-1 if reverse else 1)) % len(DIRECTION_CYCLE)]


def extension_angle(component_id, values, side):
    """Effective outward angle in the canonical recipe frame, in radians."""
    if side not in {"start", "end"} or component_id not in DIRECTIONAL_COMPONENTS:
        raise ValueError("Choose an end of a directional component")
    params = normalize_parameters(component_id, values)
    direction = params[side + "_direction"]
    if direction == "CUSTOM":
        return params[side + "_angle"]
    if direction != "TANGENT":
        return {"NEG_X": math.pi, "POS_X": 0., "POS_Y": math.pi/2, "NEG_Y": -math.pi/2}[direction]
    # Resolve the actual core tangent, including when an optional end is off.
    if component_id in semantic_paths.EXTENSION_IDS:
        params[side + "_enabled"] = True
    parts = layout_recipe(component_id, params)
    item = parts[0] if side == "start" else parts[-1]
    tangent = item.geometry.start_tangent if side == "start" else item.geometry.end_tangent
    tangent = _rotate(tangent, item.rotation)
    return math.atan2(-tangent[1], -tangent[0]) if side == "start" else math.atan2(tangent[1], tangent[0])


def edit_extension_angle(component_id, values, side, angle):
    """Edit one outward direction without altering unrelated dimensions."""
    if side not in {"start", "end"} or component_id not in DIRECTIONAL_COMPONENTS:
        raise ValueError("Choose an end of a directional component")
    angle = float(angle)
    if not math.isfinite(angle):
        raise ValueError("Enter a finite angle")
    params = dict(values)
    params[side + "_direction"] = "CUSTOM"
    params[side + "_angle"] = angle
    if component_id in semantic_paths.EXTENSION_IDS:
        params[side + "_enabled"] = True
    return params


def extension_shortcut_lines(params, component_id):
    if component_id not in DIRECTIONAL_COMPONENTS:
        return []
    start = DIRECTION_LABELS.get(params.get("start_direction"), "Tangent")
    end = DIRECTION_LABELS.get(params.get("end_direction"), "Tangent")
    lengths = ("F Both • J End (unlink)" if params.get("equal_fillets", True)
               else "F Start • J End")
    if component_id in FILLET_PAIR_COMPONENTS:
        lengths += " • Q Equal " + ("On" if params.get("equal_fillets", True) else "Off")
    else:
        lengths = "F Fascia • J End Fillet"
    if component_id in semantic_paths.EXTENSION_IDS:
        lengths += " • U/I Ends"
        start += " on" if params.get("start_enabled") else " off"
        end += " on" if params.get("end_enabled") else " off"
    return [lengths, f"G Start {start} • B End {end}",
            "F/J: Length → Angle"]


ARCHITECTURAL_LABELS = {item[0]: item[1] for item in ARCHITECTURAL_COMPONENT_ITEMS}
ALL_COMPONENT_LABELS = dict(ARCHITECTURAL_LABELS)
ALL_COMPONENT_LABELS.update(constructed_shapes.CONSTRUCTED_LABELS)

LENGTH_PARAMETER_KEYS = (
    "width", "height", "arc_depth", "secondary_arc_depth",
    "fillet_a", "fillet_b", "fascia",
    "secondary_width", "secondary_height",
    "tread1", "rise1", "tread2", "rise2",
)


DEFAULT_PARAMETERS = {
    "width": 0.030,
    "height": 0.030,
    "fullness": 1.0,
    "arc_construction_mode": "ARC_DEPTH",
    "arc_depth": 0.0062132034,
    "secondary_arc_depth": 0.0041421356,
    "bias": 0.5,
    "concave_fullness": 1.0,
    "convex_fullness": 1.0,
    "fillet_a": 0.005,
    "fillet_b": 0.005,
    "equal_fillets": True,
    "fascia": 0.020,
    "secondary_width": 0.020,
    "secondary_height": 0.020,
    "secondary_fullness": 1.0,
    "tread1": 0.020,
    "rise1": 0.015,
    "tread2": 0.020,
    "rise2": 0.015,
    "equal_steps": True,
}


def display_name(component_id: str) -> str:
    return ALL_COMPONENT_LABELS.get(component_id, component_id.replace('_', ' ').title())


def component_group(component_id: str) -> str:
    return "CONSTRUCTED" if str(component_id or "").upper() in constructed_shapes.CONSTRUCTED_IDS else "ARCHITECTURAL"


def _positive(value, fallback=0.001):
    try:
        return max(abs(float(value)), 1.0e-6)
    except Exception:
        return fallback


def _factor(value, low=.05, high=12., fallback=1.0):
    try:
        return min(high, max(low, float(value)))
    except Exception:
        return fallback


def normalize_parameters(component_id: str, values=None) -> Dict[str, float | bool | str]:
    values = dict(values or {})
    has_width = "width" in values and values.get("width") is not None
    has_arc_depth = "arc_depth" in values and values.get("arc_depth") is not None
    has_secondary_arc_depth = "secondary_arc_depth" in values and values.get("secondary_arc_depth") is not None
    p = dict(DEFAULT_PARAMETERS)
    p.update(values)

    for key in (
        "width", "height", "arc_depth", "secondary_arc_depth", "fillet_a", "fillet_b", "fascia",
        "secondary_width", "secondary_height", "tread1", "rise1", "tread2", "rise2",
    ):
        p[key] = _positive(p.get(key), DEFAULT_PARAMETERS[key])

    if not has_arc_depth:
        if component_id in {'NOSE_COVE','NOSE_COVE_PROFILE','TORUS_PROFILE','QUIRK_BEAD'}:
            p["arc_depth"] = primitive_geometry.default_torus_arc_depth(p["width"])
        else:
            p["arc_depth"] = primitive_geometry.default_arc_depth(p["width"])
    if not has_secondary_arc_depth:
        p["secondary_arc_depth"] = primitive_geometry.default_arc_depth(p["secondary_width"])

    p["arc_construction_mode"] = (
        "FULLNESS" if str(p.get("arc_construction_mode", "ARC_DEPTH")).upper() == "FULLNESS" else "ARC_DEPTH"
    )
    p["fullness"] = _factor(p.get("fullness"))
    p["secondary_fullness"] = _factor(p.get("secondary_fullness"))
    p["concave_fullness"] = _factor(p.get("concave_fullness"))
    p["convex_fullness"] = _factor(p.get("convex_fullness"))
    try:
        p["bias"] = compound_geometry._clamp_bias(p.get("bias", 0.5))
    except Exception:
        p["bias"] = 0.5

    cyma_orientation = None
    if component_id in {'CYMA_RECTA_FILLETS','CYMA_RECTA_PROFILE'}:
        cyma_orientation = "RECTA"
    elif component_id in {'CYMA_REVERSA_FILLETS','CYMA_REVERSA_PROFILE'}:
        cyma_orientation = "REVERSA"
    if cyma_orientation and has_arc_depth:
        try:
            p["arc_depth"] = abs(float(values["arc_depth"]))
        except (ValueError, TypeError):
            pass
    if cyma_orientation and p["arc_construction_mode"] == "ARC_DEPTH":
        if not has_arc_depth:
            p["arc_depth"] = compound_geometry.cyma_primary_depth(
                p["width"], p["height"], p["bias"], orientation=cyma_orientation
            )
        solution = compound_geometry.solve_cyma_from_primary_depth(
            p["width"], p["height"], p["arc_depth"], orientation=cyma_orientation
        )
        p["arc_depth"] = solution.first.sagitta
        p["bias"] = solution.bias

    if component_id in {'CLASSICAL_SCOTIA','SCOTIA_PROFILE'}:
        p.update(scotia_geometry.normalize(p["height"], values))
        if p["scotia_mode"] == "OPTICAL":
            if not has_width:
                p["width"] = p["height"] * .25
        else:
            if not has_width:
                p["width"] = p["height"] / 3.0
            p["width"] = min(p["width"], p["height"] * .95)
        p["fullness"] = _factor(p.get("fullness"))
        p["secondary_fullness"] = _factor(p.get("secondary_fullness"))
    else:
        for key in scotia_geometry.OPTION_KEYS:
            p.pop(key, None)

    if component_id in semantic_paths.IDS:
        p.update(semantic_paths.normalize(values))
        p["path_kind"]=component_id
        p["shape_mode"]=str(values.get("shape_mode","ELLIPSE"))
        if component_id=="QUIRK_BEAD":
            if not has_width: p["width"]=.020
            if not has_arc_depth: p["arc_depth"]=p["width"]*.5
        if component_id=="TORUS_PROFILE" and not has_arc_depth: p["arc_depth"]=p["width"]*.5
    else:
        for key in semantic_paths.KEYS+("path_kind",): p.pop(key,None)
    if component_id=="BEZIER_PROFILE":
        p.update(semantic_paths.normalize_bezier(values,p["width"]))
        p["start_enabled"]=p["end_enabled"]=False
    else:
        for key in semantic_paths.BEZIER_KEYS: p.pop(key,None)
    if component_id in DIRECTIONAL_COMPONENTS:
        # Missing fields in pre-G4 recipes mean tangent continuation, not
        # the new creation defaults. Never silently reinterpret legacy curves.
        for side in ("start", "end"):
            key = side + "_direction"
            default=("NEG_X" if side=="start" else "POS_X") if component_id in semantic_paths.EXTENSION_IDS else "TANGENT"
            direction = str(p.get(key, default)).upper()
            p[key] = direction if direction in _DIRECTIONS else "TANGENT"
            key = side + "_angle"
            try:
                angle = float(p.get(key, 0.0))
            except (TypeError, ValueError):
                angle = 0.0
            p[key] = angle if math.isfinite(angle) else 0.0
    else:
        for key in ("start_direction", "end_direction", "start_angle", "end_angle"):
            p.pop(key, None)

    p["equal_fillets"] = bool(p.get("equal_fillets", True))
    p["equal_steps"] = bool(p.get("equal_steps", True))
    if p["equal_fillets"]:
        p["fillet_b"] = p["fillet_a"]
    if p["equal_steps"]:
        p["tread2"] = p["tread1"]
        p["rise2"] = p["rise1"]
    return p


def scale_length_parameters(component_id: str, values, factor: float) -> Dict[str, float | bool | str]:
    """Uniformly resize only dimensional packed-component parameters."""
    try:
        factor = float(factor)
    except Exception as exc:
        raise ValueError("Resize factor must be numeric") from exc
    if factor <= 0.0:
        raise ValueError("Resize factor must be greater than zero")

    source = normalize_parameters(component_id, values)
    scaled = dict(source)
    for key in LENGTH_PARAMETER_KEYS:
        scaled[key] = max(float(source[key]) * factor, 1.0e-6)
    if component_id.startswith("CYMA_"):
        scaled["arc_depth"] = source["arc_depth"] * factor
    if component_id in {"CLASSICAL_SCOTIA","SCOTIA_PROFILE"}:
        for key in scotia_geometry.COORD_KEYS:
            scaled[key] = float(source[key]) * factor
    if component_id in semantic_paths.IDS: semantic_paths.scale_options(scaled,factor)
    if component_id=="BEZIER_PROFILE":
        for key in semantic_paths.BEZIER_KEYS: scaled[key]=float(source[key])*factor
    return normalize_parameters(component_id, scaled)


def build_recipe(component_id: str, values=None) -> List[RecipePart]:
    p = normalize_parameters(component_id, values)

    def line(length, role):
        return RecipePart("LINE", role, {"width": length, "height": length})

    def quarter(primitive_id, role):
        return RecipePart(
            primitive_id,
            role,
            {
                "width": p["width"],
                "height": p["height"],
                "shape_mode": "ELLIPSE",
                "fullness": p["fullness"],
                "arc_construction_mode": p["arc_construction_mode"],
                "arc_depth": p["arc_depth"],
            },
        )

    def cyma(primitive_id, role):
        return RecipePart(
            primitive_id,
            role,
            {
                "width": p["width"],
                "height": p["height"],
                "bias": p["bias"],
                "concave_fullness": p["concave_fullness"],
                "convex_fullness": p["convex_fullness"],
                "arc_construction_mode": p["arc_construction_mode"],
                "arc_depth": p["arc_depth"],
            },
        )

    if component_id in semantic_paths.IDS:
        return [RecipePart("SEMANTIC_PATH",component_id.lower(),p)]
    if component_id == 'OVOLO_FILLETS':
        return [line(p["fillet_a"], "fillet"), quarter("OVOLO", "ovolo"), line(p["fillet_b"], "fillet")]
    if component_id == 'CAVETTO_FILLETS':
        return [line(p["fillet_a"], "fillet"), quarter("CAVETTO", "cavetto"), line(p["fillet_b"], "fillet")]
    if component_id == 'CYMA_RECTA_FILLETS':
        return [line(p["fillet_a"], "fillet"), cyma("CYMA_RECTA", "cyma_recta"), line(p["fillet_b"], "fillet")]
    if component_id == 'CYMA_REVERSA_FILLETS':
        return [line(p["fillet_a"], "fillet"), cyma("CYMA_REVERSA", "cyma_reversa"), line(p["fillet_b"], "fillet")]
    if component_id == 'FASCIA_OVOLO_FILLET':
        return [line(p["fascia"], "fascia"), quarter("OVOLO", "ovolo"), line(p["fillet_a"], "fillet")]
    if component_id == 'FASCIA_CAVETTO_FILLET':
        return [line(p["fascia"], "fascia"), quarter("CAVETTO", "cavetto"), line(p["fillet_a"], "fillet")]
    if component_id == 'NOSE_COVE':
        return [
            RecipePart("TORUS", "nose", {
                "width": p["width"], "height": p["width"] * 0.5,
                "shape_mode": "CIRCLE", "fullness": p["fullness"],
                "arc_construction_mode": p["arc_construction_mode"],
                "arc_depth": p["arc_depth"],
            }),
            RecipePart("CAVETTO", "cove", {
                "width": p["secondary_width"], "height": p["secondary_height"],
                "shape_mode": "ELLIPSE", "fullness": p["secondary_fullness"],
                "arc_construction_mode": p["arc_construction_mode"],
                "arc_depth": p["secondary_arc_depth"],
            }),
        ]
    if component_id == 'SIMPLE_SCOTIA':
        return [RecipePart("CAVETTO", "simple_scotia", {
            "width": p["width"], "height": p["height"],
            "shape_mode": "ELLIPSE", "fullness": p["fullness"],
            "arc_construction_mode": p["arc_construction_mode"],
            "arc_depth": p["arc_depth"],
        })]
    if component_id == 'CLASSICAL_SCOTIA':
        return [RecipePart("CLASSICAL_SCOTIA", "classical_scotia", {
            "width": p["width"],
            "height": p["height"],
            "shape_mode": "CIRCLE",
            "arc_construction_mode": p["arc_construction_mode"],
            # Generic child RNA names are reused internally; packed UI exposes
            # these semantically as Upper / Lower Fullness.
            "concave_fullness": p["fullness"],
            "convex_fullness": p["secondary_fullness"],
            **{key:p[key] for key in scotia_geometry.OPTION_KEYS},
        })]
    if component_id in constructed_shapes.CONSTRUCTED_IDS:
        return [
            RecipePart("LINE", role, {"width": length, "height": length})
            for _start, _end, role, length, _angle in constructed_shapes.line_metrics(component_id, p)
        ]
    raise ValueError(f"Unknown CPC Architectural Component: {component_id}")


def _rotate(point, angle):
    c = math.cos(angle)
    s = math.sin(angle)
    return (c * point[0] - s * point[1], s * point[0] + c * point[1])


def _transform_point(point, translation, rotation):
    r = _rotate(point, rotation)
    return (r[0] + translation[0], r[1] + translation[1])


def _angle(vector):
    return math.atan2(vector[1], vector[0])


def _geometry_from_part(part: RecipePart):
    p = part.parameters
    return primitive_geometry.generate(
        part.primitive_id,
        scotia_options=p,
        width=float(p.get("width", 0.05)),
        height=float(p.get("height", 0.025)),
        shape_mode=str(p.get("shape_mode", "CIRCLE")),
        bias=float(p.get("bias", 0.5)),
        fullness=float(p.get("fullness", 1.0)),
        concave_fullness=float(p.get("concave_fullness", 1.0)),
        convex_fullness=float(p.get("convex_fullness", 1.0)),
        arc_construction_mode=str(p.get("arc_construction_mode", "FULLNESS")),
        arc_depth=float(p.get("arc_depth", primitive_geometry.default_arc_depth(float(p.get("width", 0.05))))),
    )


def _outward_direction(mode, angle, tangent):
    if mode == "TANGENT":
        return tangent
    if mode == "CUSTOM":
        return (math.cos(angle), math.sin(angle))
    return {"NEG_X": (-1.0, 0.0), "POS_X": (1.0, 0.0),
            "POS_Y": (0.0, 1.0), "NEG_Y": (0.0, -1.0)}[mode]


def _directional_layout(recipe, p):
    """Independent outward lines around an unrotated-by-direction core.

    The canonical frame aligns the core's start tangent with +X, matching
    the pre-G4 tangent-composed packed frame. Directions are expressed in
    this frame, not world coordinates. The distal start remains local zero.
    """
    first, core, last = recipe
    a, g, b = (_geometry_from_part(part) for part in recipe)
    rotation = -_angle(g.start_tangent)
    t0 = _rotate(g.start_tangent, rotation)
    t1 = _rotate(g.end_tangent, rotation)
    ds = _outward_direction(p["start_direction"], p["start_angle"], (-t0[0], -t0[1]))
    de = _outward_direction(p["end_direction"], p["end_angle"], t1)
    length_a = float(first.parameters["width"])
    start = (-ds[0]*length_a, -ds[1]*length_a)
    core_start = _rotate(g.segments[0].p0, rotation)
    translation = (start[0]-core_start[0], start[1]-core_start[1])
    end = _transform_point(g.segments[-1].p1, translation, rotation)
    return [
        LaidOutPart(first, a, (0.0, 0.0), _angle((-ds[0], -ds[1]))),
        LaidOutPart(core, g, translation, rotation),
        LaidOutPart(last, b, end, _angle(de)),
    ]


def directional_turn_delta(old_layout, new_layout, index, anchor_index):
    """Residual rotation after endpoint-frame propagation of the prior child.

    Propagation carries both the prior child's base-angle change and its
    intrinsic outgoing tangent change. Remove that intrinsic change as well
    as the upstream base rotation when applying the desired recipe frame.
    """
    old_angles = tuple(item.rotation for item in old_layout)
    new_angles = tuple(item.rotation for item in new_layout)
    delta = constructed_shapes.relative_turn_delta(
        old_angles, new_angles, index, anchor_index)
    previous = index + 1 if anchor_index else index - 1
    if 0 <= previous < len(old_layout):
        old = old_layout[previous].geometry
        new = new_layout[previous].geometry
        attr = "start_tangent" if anchor_index else "end_tangent"
        delta -= _angle(getattr(new, attr)) - _angle(getattr(old, attr))
    return constructed_shapes.wrapped_angle_delta(delta)


def layout_recipe(component_id: str, values=None) -> List[LaidOutPart]:
    """Lay out a packed component in its canonical local 2D frame.

    Architectural recipes retain tangent-relative composition. Constructed
    Shapes use canonical local point chains instead: each LINE translation,
    length and rotation is derived from its endpoints, never authored as a
    +/-90 or 180 degree constant.
    """
    component_id = str(component_id or "").upper()
    normalized = normalize_parameters(component_id, values)

    if component_id in constructed_shapes.CONSTRUCTED_IDS:
        laid_out: List[LaidOutPart] = []
        for start, _end, role, length, angle in constructed_shapes.line_metrics(component_id, normalized):
            part = RecipePart("LINE", role, {"width": length, "height": length})
            geom = _geometry_from_part(part)
            laid_out.append(LaidOutPart(part, geom, start, angle))
        return laid_out

    recipe = build_recipe(component_id, normalized)
    if component_id in DIRECTIONAL_COMPONENTS and component_id not in semantic_paths.IDS:
        # Use the original layout for legacy tangent/tangent recipes.
        if (normalized["start_direction"], normalized["end_direction"]) != ("TANGENT", "TANGENT"):
            return _directional_layout(recipe, normalized)
    laid_out: List[LaidOutPart] = []

    for index, part in enumerate(recipe):
        geom = _geometry_from_part(part)
        if index == 0:
            translation = (0.0, 0.0)
            rotation = 0.0
        else:
            prev = laid_out[-1]
            prev_seg = prev.geometry.segments[-1]
            prev_end = _transform_point(prev_seg.p1, prev.translation, prev.rotation)
            prev_tangent = _rotate(prev.geometry.end_tangent, prev.rotation)
            start_tangent = geom.start_tangent
            rotation = _angle(prev_tangent) - _angle(start_tangent) + part.turn
            start_point = geom.segments[0].p0
            rotated_start = _rotate(start_point, rotation)
            translation = (prev_end[0] - rotated_start[0], prev_end[1] - rotated_start[1])
        laid_out.append(LaidOutPart(part, geom, translation, rotation))
    return laid_out


def bounds_and_endpoints(component_id: str, values=None):
    layout = layout_recipe(component_id, values)
    if not layout:
        return None
    points = []
    for item in layout:
        for segment in item.geometry.segments:
            points.extend([
                _transform_point(segment.p0, item.translation, item.rotation),
                _transform_point(segment.h0, item.translation, item.rotation),
                _transform_point(segment.h1, item.translation, item.rotation),
                _transform_point(segment.p1, item.translation, item.rotation),
            ])
    xs = [p[0] for p in points]
    ys = [p[1] for p in points]
    first = layout[0]
    last = layout[-1]
    start = _transform_point(first.geometry.segments[0].p0, first.translation, first.rotation)
    end = _transform_point(last.geometry.segments[-1].p1, last.translation, last.rotation)
    start_tangent = _rotate(first.geometry.start_tangent, first.rotation)
    end_tangent = _rotate(last.geometry.end_tangent, last.rotation)
    return {
        "min": (min(xs), min(ys)),
        "max": (max(xs), max(ys)),
        "start": start,
        "end": end,
        "start_tangent": start_tangent,
        "end_tangent": end_tangent,
    }
