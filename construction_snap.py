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


def grid_step(settings, event):
    """Shared fixed grid, with a temporary fine increment."""
    divisions = max(1, getattr(settings, "snap_divisions", 1))
    fine = getattr(event, "shift", False) and getattr(event, "ctrl", False)
    return settings.snap_grid_spacing / divisions / (10 if fine else 1)


def aligned_target(point, references, project, radius, *, axes, endpoints, grid=None):
    """Resolve endpoint, then independent world axes, then unsnapped grid axes."""
    screen = project(point)
    if screen is None:
        return point, [], ""
    nearest = [None, None]
    end = None
    for ref in references:
        if abs(ref.z - point.z) > 1e-5:
            continue
        if endpoints:
            pixel = project(ref)
            if pixel is not None:
                distance = (pixel-screen).length
                if distance <= radius and (end is None or distance < end[0]):
                    end = distance, ref
        if axes:
            for i in (0, 1):
                candidate = point.copy()
                candidate[i] = ref[i]
                pixel = project(candidate)
                if pixel is not None:
                    distance = (pixel-screen).length
                    if distance <= radius and (nearest[i] is None or distance < nearest[i][0]):
                        nearest[i] = distance, ref
    if end:
        return end[1].copy(), [], "Endpoint"
    result = point.copy()
    guides = []
    label = ""
    for i, match in enumerate(nearest):
        if match:
            result[i] = match[1][i]
            guides.append(match[1])
            label += "XY"[i]
        elif grid:
            origin, step = grid
            result[i] = origin[i] + round_increment(point[i]-origin[i], step)
    return result, guides, ("Align "+label if label else "Grid" if grid else "")
