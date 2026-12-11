"""Developer-only offline icon generator. Run: python tools/generate_component_icons.py
Uses the actual pure CPC geometry modules; does not import or start Blender.
Never invoked by extension registration or the UI.
"""
import ast
import importlib
import math
import struct
import sys
import types
import zlib
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
PACKAGE = "_cpc_icon_source"
package = types.ModuleType(PACKAGE)
package.__path__ = [str(ROOT)]
sys.modules[PACKAGE] = package
architectural_recipes = importlib.import_module(PACKAGE + ".architectural_recipes")
compound_geometry = importlib.import_module(PACKAGE + ".compound_geometry")
constructed_shapes = importlib.import_module(PACKAGE + ".constructed_shapes")
primitive_geometry = importlib.import_module(PACKAGE + ".primitive_geometry")

# Read the literal enum without importing properties.py (which requires bpy).
def basic_items():
    for node in ast.parse((ROOT / "properties.py").read_text(encoding="utf-8")).body:
        if isinstance(node, ast.Assign) and any(
            isinstance(t, ast.Name) and t.id == "PARAMETRIC_PART_ITEMS" for t in node.targets
        ):
            return ast.literal_eval(node.value)
    raise RuntimeError("PARAMETRIC_PART_ITEMS not found")

PARAMETRIC_PART_ITEMS = basic_items()
_SIZE = 128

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


def _sample_segment(seg, steps=64):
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
        values = ({"start_direction": "NEG_X", "end_direction": "POS_X"}
                  if component_id in architectural_recipes.DIRECTIONAL_COMPONENTS else None)
        sources = [
            (part.geometry, part.translation, part.rotation)
            for part in architectural_recipes.layout_recipe(component_id, values)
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
    scale = (size * 0.90625) / extent
    cx, cy = (min_x+max_x)/2, (min_y+max_y)/2
    alpha = [0.0] * (size * size)
    radius = max(1.25, size * 0.04375)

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
        pixels.extend((0.94 * a, 0.94 * a, 0.94 * a, a))
    return pixels



def write_png(path, pixels, size=_SIZE):
    # 16 gray levels, opaque dark tile. Same design as packaged images.
    def chunk(tag, data):
        return struct.pack(">I", len(data)) + tag + data + struct.pack(
            ">I", zlib.crc32(tag + data) & 0xffffffff
        )
    rows = bytearray()
    for y in reversed(range(size)):
        rows.append(0)
        for x in range(0, size, 2):
            a = int(math.floor(15 * pixels[(y * size + x) * 4 + 3] + 0.5))
            b = int(math.floor(15 * pixels[(y * size + x + 1) * 4 + 3] + 0.5))
            rows.append((a << 4) | b)
    palette = bytes(v for i in range(16) for v in [round(48 + 192 * i / 15)] * 3)
    png = (b"\x89PNG\r\n\x1a\n"
           + chunk(b"IHDR", struct.pack(">IIBBBBB", size, size, 4, 3, 0, 0, 0))
           + chunk(b"PLTE", palette)
           + chunk(b"IDAT", zlib.compress(bytes(rows)))
           + chunk(b"IEND", b""))
    path.write_bytes(png)


def main():
    target = ROOT / "icons"
    target.mkdir(exist_ok=True)
    for _, ident, _, _ in CATALOGUE:
        write_png(target / (ident + ".png"), rasterize(default_chains(ident)))
        print(f"Generated {ident}.png")


if __name__ == "__main__":
    main()
