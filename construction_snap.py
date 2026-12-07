"""CPC construction-grid math. No Blender dependency.

Coordinates and spacing are in the same units as the builder plane.
The construction grid is anchored at the CPC builder origin (3D cursor).
"""
import math


def round_increment(value, spacing):
    if not math.isfinite(spacing) or spacing <= 0:
        raise ValueError("Grid spacing must be positive and finite")
    if not math.isfinite(value):
        raise ValueError("Grid coordinate must be finite")
    q = value / spacing
    return math.copysign(math.floor(abs(q) + 0.5) * spacing, q)


def snap_xy(point, origin, spacing):
    """Round local X/Y independently; retain the construction plane's Z."""
    return (
        origin[0] + round_increment(point[0] - origin[0], spacing),
        origin[1] + round_increment(point[1] - origin[1], spacing),
        origin[2],
    )
