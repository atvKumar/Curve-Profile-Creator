"""Planar tangent continuation math, independent of Blender."""
import math


def continuation_angle(inward, outward):
    """Rotate the source entry's inward vector to the previous exit's outward vector."""
    a=tuple(float(x) for x in inward)
    b=tuple(float(x) for x in outward)
    if len(a)!=3 or len(b)!=3 or not all(math.isfinite(x) for x in (*a,*b)):
        raise ValueError("Repeat requires finite 3D endpoint tangents")
    for x,y,z in (a,b):
        length=math.hypot(x,y)
        if length<=1e-8 or abs(z)>length*1e-5:
            raise ValueError("Repeat requires nondegenerate tangents in the profile XY plane")
    return math.atan2(b[1],b[0])-math.atan2(a[1],a[0])
