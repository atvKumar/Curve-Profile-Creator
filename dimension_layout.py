"""Small, renderer-independent screen-space dimension callout planner.

Connected profile paths are obstacles. Prefer an exterior label with a
clear leader; if the convex exterior is off screen, use a clear interior
location rather than clipping the text. This is a drafting heuristic, not
a geometric inside/outside classification of an open profile.
"""
from dataclasses import dataclass
import math


@dataclass(frozen=True)
class Callout:
    box: tuple
    anchor: tuple
    leader_end: tuple
    outside: bool
    crossings: int


def _overlap(a,b):
    return a[0]<=b[2] and a[2]>=b[0] and a[1]<=b[3] and a[3]>=b[1]


def _contains(box,p):
    return box[0]<=p[0]<=box[2] and box[1]<=p[1]<=box[3]


def _segment_box(a,b):
    return min(a[0],b[0]),min(a[1],b[1]),max(a[0],b[0]),max(a[1],b[1])


def _clip_interval(a,b,box):
    if not _overlap(_segment_box(a,b),box):return None
    # Liang-Barsky slab intersection (including collinear/touching).
    low,high=0.,1.
    for i in (0,1):
        d=b[i]-a[i]
        if abs(d)<1e-10:
            if not box[i]<=a[i]<=box[i+2]:return None
        else:
            t,u=(box[i]-a[i])/d,(box[i+2]-a[i])/d
            low=max(low,min(t,u));high=min(high,max(t,u))
            if low>high:return None
    return low,high


def _segment_hits_box(a,b,box):
    return _clip_interval(a,b,box) is not None


def _cross(a,b,c):
    return (b[0]-a[0])*(c[1]-a[1])-(b[1]-a[1])*(c[0]-a[0])


def _hull(points):
    pts=sorted(set(points))
    if len(pts)<3:return pts
    def half(seq):
        h=[]
        for p in seq:
            while len(h)>=2 and _cross(h[-2],h[-1],p)<=0:h.pop()
            h.append(p)
        return h
    return half(pts)[:-1]+half(reversed(pts))[:-1]


def _outside(box,hull):
    if len(hull)<3:return True
    if any(_contains(box,p) for p in hull):return False
    center=((box[0]+box[2])/2,(box[1]+box[3])/2)
    edges=list(zip(hull,hull[1:]+hull[:1]))
    if all(_cross(a,b,center)>=-1e-8 for a,b in edges):return False
    return not any(_segment_hits_box(a,b,box) for a,b in edges)


def _segment_cross(a,b,c,d):
    # Count any crossing, including collinear overlaps. The caller ignores
    # the first few pixels of the leader where it intentionally meets the
    # selected curve.
    if not _overlap(_segment_box(a,b),_segment_box(c,d)):return 0
    u,v=_cross(a,b,c),_cross(a,b,d)
    w,x=_cross(c,d,a),_cross(c,d,b)
    return int(u*v<=1e-8 and w*x<=1e-8)


def _unit(v):
    n=math.hypot(*v)
    return (v[0]/n,v[1]/n) if n>1e-9 else (0.,1.)


def anchor_on_paths(paths,view):
    """Choose a stable visible anchor on the selected actual projected path."""
    segments=[]
    for path in paths:
        for a,b in zip(path,path[1:]):
            clipped=_clip_interval(a,b,view)
            if clipped is None:continue
            lo,hi=clipped
            u=(a[0]+(b[0]-a[0])*lo,a[1]+(b[1]-a[1])*lo)
            v=(a[0]+(b[0]-a[0])*hi,a[1]+(b[1]-a[1])*hi)
            distance=math.dist(u,v)
            if distance>1e-7:segments.append((u,v,distance))
    if not segments:return None
    total=sum(s[2] for s in segments)
    half=total*.5
    for a,b,n in segments:
        if half<=n:
            t=half/n
            return (a[0]+(b[0]-a[0])*t,a[1]+(b[1]-a[1])*t),_unit((b[0]-a[0],b[1]-a[1]))
        half-=n
    a,b,_=segments[-1]
    return b,_unit((b[0]-a[0],b[1]-a[1]))


def place_callout(anchor,tangent,paths,label_size,view,*,preferred=None,reserved=(),clearance=6.,previous=None):
    """Find a readable label/leader, testing actual connected path segments."""
    w,h=label_size
    if w>view[2]-view[0] or h>view[3]-view[1] or not _contains(view,anchor):return None
    clean=[tuple(tuple(p) for p in path) for path in paths if path]
    segments=[(a,b,_segment_box(a,b)) for path in clean for a,b in zip(path,path[1:])]
    points=[p for path in clean for p in path]
    hull=_hull(points)
    def make_box(x,y):return (x-w/2,y-h/2,x+w/2,y+h/2)
    def valid_box(box):
        return (view[0]<=box[0] and view[1]<=box[1] and box[2]<=view[2] and box[3]<=view[3]
                and not _contains(box,anchor) and not any(_overlap(box,r) for r in reserved))
    def leader_end(box):
        return min(max(anchor[0],box[0]),box[2]),min(max(anchor[1],box[1]),box[3])
    def evaluate(box,margin,outside=None):
        if not valid_box(box):return None
        expanded=(box[0]-margin,box[1]-margin,box[2]+margin,box[3]+margin)
        if any(_overlap(bounds,expanded) and _segment_hits_box(a,b,expanded) for a,b,bounds in segments):return None
        end=leader_end(box)
        v=_unit((end[0]-anchor[0],end[1]-anchor[1]))
        dist=math.dist(anchor,end)
        start=(anchor[0]+v[0]*min(clearance,dist),anchor[1]+v[1]*min(clearance,dist))
        bounds=_segment_box(start,end)
        crossings=sum(_segment_cross(start,end,a,b) for a,b,sb in segments if _overlap(sb,bounds))
        return Callout(box,anchor,end,_outside(box,hull) if outside is None else outside,crossings)
    # Hysteresis: keep the accepted screen-relative offset as the curve
    # moves or zooms. Require less clearance to retain a legal position
    # than to choose a new one. Do not re-rank two nearly equal locations
    # every redraw. If the translated label cannot fit, keep its last
    # screen location before searching for an alternative.
    if previous is not None and previous.crossings==0:
        cx=(previous.box[0]+previous.box[2])/2
        cy=(previous.box[1]+previous.box[3])/2
        dx,dy=anchor[0]-previous.anchor[0],anchor[1]-previous.anchor[1]
        for x,y in ((cx+dx,cy+dy),(cx,cy)):
            held=evaluate(make_box(x,y),max(1.5,clearance*.45))
            if held and held.crossings==0:return held

    normal=_unit((-tangent[1],tangent[0]))
    pref=_unit(preferred if preferred is not None else normal)
    upper_right=_unit((1.,1.))
    directions=[upper_right,normal,(-normal[0],-normal[1]),pref,(-pref[0],-pref[1])]
    directions.extend((math.cos(i*math.tau/16),math.sin(i*math.tau/16)) for i in range(16))
    positions=[]
    # A few expanding offsets plus the four outside bounding-box sides.
    # These accommodate both small profiles and recessed components deep
    # inside a large outline, without a viewport-wide scan.
    for dx,dy in directions:
        base=abs(dx)*w/2+abs(dy)*h/2
        for gap in (12,24,42,70,110,170,250,420):
            r=base+gap*max(.75,clearance/6)
            positions.append((anchor[0]+dx*r,anchor[1]+dy*r))
    if points:
        l,b,r,t=min(p[0] for p in points),min(p[1] for p in points),max(p[0] for p in points),max(p[1] for p in points)
        positions.extend(((l-w/2-2*clearance,anchor[1]),(r+w/2+2*clearance,anchor[1]),
                          (anchor[0],b-h/2-2*clearance),(anchor[0],t+h/2+2*clearance)))
    candidates=[];seen=set()
    for x,y in positions:
        key=(round(x,2),round(y,2))
        if key in seen:continue
        seen.add(key)
        box=make_box(x,y)
        if not valid_box(box):continue
        outside=_outside(box,hull)
        direction=_unit((x-anchor[0],y-anchor[1]))
        end=leader_end(box)
        # Small preference for the normal/circle exterior, but actual
        # leader distance and connected outline dominate.
        score=(math.dist(anchor,end)+5*(1-pref[0]*direction[0]-pref[1]*direction[1])
               +30*(1-upper_right[0]*direction[0]-upper_right[1]*direction[1]))
        candidates.append((not outside,score,box,end))
    best=None;rank=None
    for inside,score,box,end in sorted(candidates,key=lambda q:q[:2]):
        result=evaluate(box,clearance,not inside)
        if result is None:continue
        crossings=result.crossings
        if crossings==0:return result
        candidate_rank=(crossings,inside,score)
        if rank is None or candidate_rank<rank:best,rank=result,candidate_rank
    return best
