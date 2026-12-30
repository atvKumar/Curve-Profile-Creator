"""Pure geometry for continuous profile drawing.

Transient spans are not persistent component types. Finish emits a single
open native Bezier payload using the established CUSTOM_BEZIER schema.
"""
import math
from .primitive_geometry import CubicSegment, cubic_ellipse_arc

_EPS = 1e-9


def _xy(p):
    p = (float(p[0]), float(p[1]))
    if not all(math.isfinite(v) for v in p):
        raise ValueError("Non-finite drawing coordinate")
    return p


def _sub(a, b):
    return (a[0]-b[0], a[1]-b[1])


def _unit(v):
    v = _xy(v)
    n = math.hypot(*v)
    if n <= _EPS:
        raise ValueError("A nonzero direction is required")
    return (v[0]/n, v[1]/n)


def line_span(start, end):
    a, b = _xy(start), _xy(end)
    dx, dy = _sub(b,a)
    if math.hypot(dx,dy) <= _EPS:
        raise ValueError("Choose a different endpoint")
    return (CubicSegment(a, (a[0]+dx/3,a[1]+dy/3),
                         (b[0]-dx/3,b[1]-dy/3), b),)


def bezier_span(start, end, *, start_handle=None, end_handle=None):
    """Construct one cubic using the outgoing vectors of dragged anchors.

    A plain click has no constrained tangent; its side points down the chord.
    A dragged endpoint mirrors its outgoing vector to obtain the incoming side.
    """
    line = line_span(start, end)[0]
    a, b = line.p0, line.p1
    h0, h1 = line.h0, line.h1
    if start_handle is not None:
        dx, dy = _xy(start_handle)
        h0 = (a[0]+dx, a[1]+dy)
    if end_handle is not None:
        dx, dy = _xy(end_handle)
        h1 = (b[0]-dx, b[1]-dy)
    return (CubicSegment(a,h0,h1,b),)


def split_cubic(controls, t):
    """Exact de Casteljau split in any dimension, without resampling."""
    if len(controls) != 4 or not math.isfinite(t) or not 0 < t < 1:
        raise ValueError("Choose a point inside the Bézier span")
    p = tuple(tuple(float(v) for v in point) for point in controls)
    if not p[0] or any(len(point)!=len(p[0]) or not all(math.isfinite(v) for v in point) for point in p):
        raise ValueError("Invalid cubic controls")
    def mix(a,b):
        return tuple((1-t)*x+t*y for x,y in zip(a,b))
    a,b,c = (mix(p[i],p[i+1]) for i in range(3))
    d,e = mix(a,b),mix(b,c)
    f = mix(d,e)
    return (p[0],a,d,f),(f,e,c,p[3])


def tangent_arc_span(start, tangent, end):
    """Unique tangent circular arc, sampled as <=90 degree cubic spans."""
    a, b = _xy(start), _xy(end)
    tx, ty = _unit(tangent)
    dx, dy = _sub(b,a)
    chord = math.hypot(dx,dy)
    if chord <= _EPS:
        raise ValueError("Choose a different endpoint")
    c = dx*tx+dy*ty
    s = -dx*ty+dy*tx
    if abs(s) <= chord*1e-7:
        if c > 0:
            return line_span(a,b)
        raise ValueError("Backward collinear arc is undefined")
    theta = 2*math.atan2(s,c)
    if abs(theta) >= math.tau-1e-4:
        raise ValueError("Arc too close to a full circle")
    radius_signed = chord*chord/(2*s)
    center = (a[0]-ty*radius_signed,a[1]+tx*radius_signed)
    radius = abs(radius_signed)
    start_angle = math.atan2(a[1]-center[1],a[0]-center[0])
    count = max(1,math.ceil(abs(theta)/(math.pi/2)))
    spans = [cubic_ellipse_arc(center,radius,radius,
                                start_angle+theta*i/count,
                                start_angle+theta*(i+1)/count)
             for i in range(count)]
    # Pin endpoints to the user-selected coordinates (avoid round-off drift).
    f,l = spans[0],spans[-1]
    if count == 1:
        spans[0] = CubicSegment(a,f.h0,f.h1,b)
    else:
        spans[0] = CubicSegment(a,f.h0,f.h1,f.p1)
        spans[-1] = CubicSegment(l.p0,l.h0,l.h1,b)
    return tuple(spans)


def end_tangent(spans):
    last = spans[-1]
    return _unit(_sub(last.p1,last.h1))


def sample(spans, steps=20):
    chain = []
    for seg in spans:
        for i in range(steps+1):
            if i == 0 and chain:
                continue
            t = i/steps
            u = 1-t
            chain.append(tuple(u**3*seg.p0[k]+3*u*u*t*seg.h0[k]+
                               3*u*t*t*seg.h1[k]+t**3*seg.p1[k]
                               for k in (0,1)))
    return chain


def bezier_spec(spans, *, aligned_indices=()):
    """Return native point data in a frame whose origin is the first point."""
    spans = tuple(spans)
    if not spans:
        raise ValueError("Draw at least one span")
    origin = spans[0].p0
    for prev, nxt in zip(spans, spans[1:]):
        if math.hypot(*_sub(prev.p1,nxt.p0)) > _EPS:
            raise ValueError("Drawing spans are disconnected")
    if math.hypot(*_sub(spans[-1].p1,origin)) <= _EPS:
        raise ValueError("Closed drawing is not supported in this checkpoint")

    def xyz(p):
        return [p[0]-origin[0],p[1]-origin[1],0.0]

    points = []
    aligned_indices = set(aligned_indices)
    for i in range(len(spans)+1):
        co = spans[0].p0 if i == 0 else spans[i-1].p1
        left = spans[i-1].h1 if i else (2*co[0]-spans[0].h0[0],2*co[1]-spans[0].h0[1])
        right = spans[i].h0 if i < len(spans) else (2*co[0]-spans[-1].h1[0],2*co[1]-spans[-1].h1[1])
        handle_type = "FREE"
        if i in aligned_indices:
            l,r = _sub(left,co),_sub(right,co)
            magnitude = math.hypot(*l)*math.hypot(*r)
            if magnitude > _EPS**2 and l[0]*r[0]+l[1]*r[1]<0 and abs(l[0]*r[1]-l[1]*r[0])<=magnitude*1e-7:
                handle_type = "ALIGNED"
        points.append({"co":xyz(co),"handle_left":xyz(left),"handle_right":xyz(right),
                       "handle_left_type":handle_type,"handle_right_type":handle_type,
                       "radius":1.0,"tilt":0.0,"weight_softbody":0.0})
    return {"version":1,"spline_type":"BEZIER","cyclic":False,
            "resolution_u":24,"curve_resolution_u":24,"render_resolution_u":24,
            "points":points}
