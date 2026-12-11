"""Pure C2 optical Scotia kernel, without Blender or numerical dependencies."""
import math

COORD_KEYS = ("scotia_p1_x", "scotia_p1_y", "scotia_p2_x", "scotia_p2_y")
TENSION_KEYS = ("scotia_start_tension", "scotia_end_tension")
OPTION_KEYS = ("scotia_mode",) + COORD_KEYS + TENSION_KEYS
MODE_ITEMS = (
    ("CLASSICAL", "Classical", "Original two-radius circular or fullness construction"),
    ("OPTICAL", "Compound Optical", "Two movable XY points and a C2 interpolating spline"),
)
DEFAULT_RATIOS = (.107, .029, -.09, .884)


def finite(value, fallback):
    try:
        value = float(value)
    except (TypeError, ValueError, OverflowError):
        return fallback
    return value if math.isfinite(value) else fallback


def normalize(height, values=None):
    """Signed X; ordered Y with a scale-relative minimum separation."""
    values = values or {}
    height = max(finite(height, .03), 1e-6)
    p = {"scotia_mode": "OPTICAL" if values.get("scotia_mode") == "OPTICAL" else "CLASSICAL"}
    for key, ratio in zip(COORD_KEYS, DEFAULT_RATIOS):
        p[key] = finite(values.get(key), height*ratio)
    eps = max(height*1e-5, 1e-9)
    y2 = min(height-eps, max(2*eps, p["scotia_p2_y"]))
    y1 = min(y2-eps, max(eps, p["scotia_p1_y"]))
    p["scotia_p1_y"], p["scotia_p2_y"] = y1, y2
    for key, default in zip(TENSION_KEYS, (.95, .75)):
        p[key] = min(2., max(.05, finite(values.get(key),default)))
    return p


def add(a,b):
    return (a[0]+b[0],a[1]+b[1])


def sub(a,b):
    return (a[0]-b[0],a[1]-b[1])


def mul(a,s):
    return (a[0]*s,a[1]*s)


def solve(height, projection, values=None):
    """Normalized options, cubic tuples, chord-length knot intervals.

    C2 continuity is with respect to the common chord-length parameter,
    not each cubic's independent [0,1] parameter.
    """
    height = max(finite(height,.03),1e-6)
    projection = max(finite(projection,height*.25),0.)
    p = normalize(height,values)
    points = ((0.,0.), (p["scotia_p1_x"],p["scotia_p1_y"]),
              (p["scotia_p2_x"],p["scotia_p2_y"]), (-projection,height))
    h = tuple(math.dist(a,b) for a,b in zip(points,points[1:]))
    if not all(math.isfinite(v) and v > 0 for v in h):
        raise ValueError("Scotia points must be finite and distinct")
    sec = [mul(sub(b,a),1/v) for a,b,v in zip(points,points[1:],h)]
    m0 = (p["scotia_start_tension"],0.)
    m3 = (-p["scotia_end_tension"],0.)
    a,b,c,d = 2*(h[0]+h[1]),h[0],h[2],2*(h[1]+h[2])
    scale = max(a,b,c,d)
    a,b,c,d = a/scale,b/scale,c/scale,d/scale
    r1 = sub(mul(add(mul(sec[0],h[1]/scale),mul(sec[1],h[0]/scale)),3),mul(m0,h[1]/scale))
    r2 = sub(mul(add(mul(sec[1],h[2]/scale),mul(sec[2],h[1]/scale)),3),mul(m3,h[1]/scale))
    det = a*d-b*c
    m1 = mul(sub(mul(r1,d),mul(r2,b)),1/det)
    m2 = mul(sub(mul(r2,a),mul(r1,c)),1/det)
    m = (m0,m1,m2,m3)
    spans = tuple((points[i],add(points[i],mul(m[i],length/3)),
                   sub(points[i+1],mul(m[i+1],length/3)),points[i+1])
                  for i,length in enumerate(h))
    if not all(math.isfinite(v) for span in spans for point in span for v in point):
        raise ValueError("Scotia spline produced non-finite handles")
    return p,spans,h


def shape_warning(spans, height, steps=64):
    """Sampled diagnostics, not a proof of global fairness."""
    pos = neg = reverse = stationary = False
    eps = max(float(height)*1e-8,1e-14)
    for a,b,c,d in spans:
        v0,v1,v2 = sub(b,a),sub(c,b),sub(d,c)
        for i in range(steps+1):
            t=i/steps
            u=1-t
            velocity=mul(add(add(mul(v0,u*u),mul(v1,2*u*t)),mul(v2,t*t)),3)
            accel=mul(add(mul(sub(v1,v0),u),mul(sub(v2,v1),t)),6)
            speed=math.hypot(*velocity)
            if speed <= eps:
                stationary=True
                continue
            reverse |= velocity[1] < -eps
            cross=velocity[0]*accel[1]-velocity[1]*accel[0]
            threshold=eps*max(math.hypot(*accel),eps)
            pos |= cross > threshold
            neg |= cross < -threshold
    if stationary:
        return "Near-stationary tangent"
    if reverse:
        return "Vertical reversal"
    if pos and neg:
        return "Curvature inflection"
    return ""
