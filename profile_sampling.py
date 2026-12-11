"""Pure, deterministic cubic sampling for CPC production profiles."""
import math


def _sub(a,b):
    return tuple(x-y for x,y in zip(a,b))


def _dot(a,b):
    return sum(x*y for x,y in zip(a,b))


def _length(a):
    return math.sqrt(_dot(a,a))


def _lerp(a,b,t):
    return tuple(x+(y-x)*t for x,y in zip(a,b))


def _distance_segment(p,a,b):
    d=_sub(b,a)
    l2=_dot(d,d)
    if l2<=1e-24:
        return _length(_sub(p,a))
    t=max(0.,min(1.,_dot(_sub(p,a),d)/l2))
    return _length(_sub(p,_lerp(a,b,t)))


def is_straight(c):
    """Only collapse a monotone collinear cubic, never a loop or reversal."""
    a,h,k,b=c
    d=_sub(b,a)
    size=_length(d)
    if size<=1e-10:
        return False
    axis=tuple(x/size for x in d)
    eps=max(1e-10,size*1e-7)
    x,y=_dot(_sub(h,a),axis),_dot(_sub(k,a),axis)
    return (_distance_segment(h,a,b)<=eps and _distance_segment(k,a,b)<=eps
            and -eps<=x<=y+eps and y<=size+eps)


def _split(c,t=.5):
    a,b,d,e=c
    ab=_lerp(a,b,t); bd=_lerp(b,d,t); de=_lerp(d,e,t)
    left=_lerp(ab,bd,t); right=_lerp(bd,de,t)
    m=_lerp(left,right,t)
    return (a,ab,left,m),(m,right,de,e)


def _angle(c):
    vectors=[_sub(b,a) for a,b in zip(c,c[1:]) if _length(_sub(b,a))>1e-12]
    result=0.
    for a,b in zip(vectors,vectors[1:]):
        cos=_dot(a,b)/(_length(a)*_length(b))
        result+=math.acos(max(-1.,min(1.,cos)))
    return result


def sample_span(c,quality,override=0):
    """Return samples in input direction; quality controls relative flatness and turn."""
    c=tuple(tuple(float(x) for x in p) for p in c)
    if len(c)!=4 or any(len(p)!=3 or not all(math.isfinite(x) for x in p) for p in c):
        raise ValueError("Expected four finite 3D Bézier control coordinates")
    straight=is_straight(c)
    if override:
        n=max(1,min(256,int(override)))
        if straight:
            return [_lerp(c[0],c[3],i/n) for i in range(n+1)]
        return [_split(c,i/n)[0][-1] for i in range(n+1)]
    if straight:
        return [c[0],c[3]]
    if all(_length(_sub(p,c[0]))<=1e-12 for p in c):
        raise ValueError("Degenerate Bézier span")
    q=max(1,min(24,int(quality)))
    size=sum(_length(_sub(b,a)) for a,b in zip(c,c[1:]))
    tolerance=max(1e-10,size*.08/(q*q))
    angle_limit=math.radians(90/q)
    points=[c[0]]
    def visit(span,depth):
        a,h,k,b=span
        flat=max(_distance_segment(h,a,b),_distance_segment(k,a,b))
        if flat<=tolerance and _angle(span)<=angle_limit:
            points.append(b)
        elif depth>=12:
            raise ValueError("Adaptive sampling limit reached; lower Global Resolution or use an override")
        else:
            left,right=_split(span)
            visit(left,depth+1); visit(right,depth+1)
    visit(c,0)
    return points
