"""CPC 0.5.0 G1: geometry-derived tool icons, independent of scene geometry.

The catalogue is read from the legacy enums. This is a presentation adapter,
not the future authoritative component model. No geometry or recipe changes.
"""
import math

import bpy.utils.previews

from . import architectural_recipes, compound_geometry, constructed_shapes, primitive_geometry
from .properties import PARAMETRIC_PART_ITEMS

_SIZE = 64
_previews = None

CATALOGUE = tuple(
    (group, ident, label, description)
    for group, entries in (
        ("BASIC", PARAMETRIC_PART_ITEMS),
        ("CONSTRUCTED", constructed_shapes.CONSTRUCTED_SHAPE_ITEMS),
        ("ARCH", architectural_recipes.ARCHITECTURAL_COMPONENT_ITEMS),
    )
    for ident, label, description in entries
)
_BY_ID = {entry[1]: entry for entry in CATALOGUE}


def entry(component_id):
    return _BY_ID.get(component_id)


def _basic_geometry(component_id):
    # Match the existing fresh-scene RNA defaults and selection callbacks.
    width, height = 0.05, 0.025
    if component_id in {"CYMA_RECTA", "CYMA_REVERSA"}:
        depth = compound_geometry.cyma_primary_depth(
            width, height, 0.5,
            orientation="RECTA" if component_id == "CYMA_RECTA" else "REVERSA",
        )
    else:
        depth = primitive_geometry.default_arc_depth_for_primitive(component_id, width)
    return primitive_geometry.generate(
        component_id, width=width, height=height, shape_mode="CIRCLE",
        bias=0.5, fullness=1.0, concave_fullness=1.0, convex_fullness=1.0,
        arc_construction_mode="ARC_DEPTH", arc_depth=depth,
    )


def _sample_segment(seg, steps=32):
    for i in range(steps + 1):
        t = i / steps
        u = 1.0 - t
        yield tuple(
            u**3 * seg.p0[k] + 3*u*u*t * seg.h0[k]
            + 3*u*t*t * seg.h1[k] + t**3 * seg.p1[k]
            for k in (0, 1)
        )


def default_chains(component_id):
    """Sample the actual current kernels without allocating Blender objects."""
    item = entry(component_id)
    if not item:
        raise ValueError(f"Unknown CPC palette component: {component_id}")
    group = item[0]
    if group == "BASIC":
        sources = [(_basic_geometry(component_id), (0.0, 0.0), 0.0)]
    else:
        sources = [
            (part.geometry, part.translation, part.rotation)
            for part in architectural_recipes.layout_recipe(component_id)
        ]
    chains = []
    for geom, (dx, dy), angle in sources:
        c, s = math.cos(angle), math.sin(angle)
        chain = []
        for seg in geom.segments:
            for x, y in _sample_segment(seg):
                point = (dx+c*x-s*y, dy+s*x+c*y)
                if not chain or point != chain[-1]:
                    chain.append(point)
        if len(chain) >= 2:
            chains.append(chain)
    return chains


def rasterize(chains, size=_SIZE):
    """Antialiased monochrome RGBA preview, uniformly fitted to a square."""
    points = [p for chain in chains for p in chain]
    if not points or not all(math.isfinite(v) for p in points for v in p):
        raise ValueError("No finite drawable geometry")
    min_x, max_x = min(p[0] for p in points), max(p[0] for p in points)
    min_y, max_y = min(p[1] for p in points), max(p[1] for p in points)
    extent = max(max_x-min_x, max_y-min_y)
    if extent <= 1e-12:
        raise ValueError("Degenerate preview")
    scale = (size * 0.72) / extent
    cx, cy = (min_x+max_x)/2, (min_y+max_y)/2
    alpha = [0.0] * (size * size)
    radius = max(1.25, size * 0.035)

    def map_point(p):
        return (p[0]-cx)*scale + size/2, (p[1]-cy)*scale + size/2

    for chain in chains:
        mapped = [map_point(p) for p in chain]
        for a, b in zip(mapped, mapped[1:]):
            vx, vy = b[0]-a[0], b[1]-a[1]
            denom = vx*vx + vy*vy
            if denom < 1e-15:
                continue
            pad = radius + 1
            for y in range(max(0, math.floor(min(a[1], b[1])-pad)),
                           min(size, math.ceil(max(a[1], b[1])+pad)+1)):
                for x in range(max(0, math.floor(min(a[0], b[0])-pad)),
                               min(size, math.ceil(max(a[0], b[0])+pad)+1)):
                    px, py = x+0.5-a[0], y+0.5-a[1]
                    t = max(0.0, min(1.0, (px*vx+py*vy)/denom))
                    dist = math.hypot(px-t*vx, py-t*vy)
                    coverage = max(0.0, min(1.0, radius+0.5-dist))
                    idx = y*size+x
                    alpha[idx] = max(alpha[idx], coverage)
    pixels = []
    for a in alpha:
        pixels.extend((0.94, 0.94, 0.94, a))
    return pixels


def icon_id(component_id):
    if _previews is None:
        return 0
    preview = _previews.get(component_id)
    return preview.icon_id if preview is not None else 0


def register():
    global _previews
    unregister()
    try:
        _previews = bpy.utils.previews.new()
    except Exception as exc:
        print(f"[CPC] Component previews unavailable: {exc}")
        return
    for _, ident, _, _ in CATALOGUE:
        try:
            pixels = rasterize(default_chains(ident))
            preview = _previews.new(ident)
            preview.icon_size = (_SIZE, _SIZE)
            preview.icon_pixels_float = pixels
            preview.image_size = (_SIZE, _SIZE)
            preview.image_pixels_float = pixels
        except Exception as exc:
            if ident in _previews:
                del _previews[ident]
            print(f"[CPC] Palette icon {ident}: {exc}; using text fallback")


def unregister():
    global _previews
    if _previews is not None:
        bpy.utils.previews.remove(_previews)
        _previews = None
