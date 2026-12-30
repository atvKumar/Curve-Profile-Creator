"""Conservative 2D curve-to-CPC recognition. No Blender dependency."""
from dataclasses import dataclass
import math

from .primitive_geometry import CubicSegment, circular_segments_from_chord_depth


def sub(a,b): return (a[0]-b[0],a[1]-b[1])
def add(a,b): return (a[0]+b[0],a[1]+b[1])
def mul(a,k): return (a[0]*k,a[1]*k)
def dot(a,b): return a[0]*b[0]+a[1]*b[1]
def cross(a,b): return a[0]*b[1]-a[1]*b[0]
def norm(a): return math.hypot(*a)
def distance(a,b): return norm(sub(a,b))


def line_span(a,b):
    d=sub(b,a)
    return CubicSegment(a,add(a,mul(d,1/3)),add(a,mul(d,2/3)),b)


def sample(s,t):
    u=1-t
    return tuple(u**3*s.p0[i]+3*u*u*t*s.h0[i]+3*u*t*t*s.h1[i]+t**3*s.p1[i] for i in range(2))


def reverse(s):
    return CubicSegment(s.p1,s.h1,s.h0,s.p0)


def _move_start(s,p):
    return CubicSegment(p,add(s.h0,sub(p,s.p0)),s.h1,s.p1)


def _move_end(s,p):
    return CubicSegment(s.p0,s.h0,add(s.h1,sub(p,s.p1)),p)


def chain_paths(paths,weld):
    """Join a single non-branching path; reject unrelated/ambiguous geometry."""
    paths=[list(p) for p in paths if p]
    if not paths:
        raise ValueError("No usable curve spans")
    nodes=[]; edges=[]; links=[]
    def node(pos):
        hits=[i for i,p in enumerate(nodes) if distance(p,pos)<=weld]
        if len(hits)>1:
            raise ValueError("Ambiguous nearby curve endpoints")
        if hits: return hits[0]
        nodes.append(pos); links.append([])
        return len(nodes)-1
    for i,p in enumerate(paths):
        a,b=node(p[0].p0),node(p[-1].p1)
        edges.append((a,b))
        links[a].append(i); links[b].append(i)
    if any(len(x)>2 for x in links):
        raise ValueError("Branching curve: select a single profile outline")
    ends=[i for i,x in enumerate(links) if len(x)==1]
    if len(ends) not in (0,2):
        raise ValueError("Disconnected curves: select one profile outline")
    start=ends[0] if ends else edges[0][0]
    n=start; used=set(); result=[]
    while True:
        options=[i for i in links[n] if i not in used]
        if not options: break
        i=options[0]; used.add(i)
        a,b=edges[i]
        p=paths[i] if a==n else [reverse(s) for s in reversed(paths[i])]
        n=b if a==n else a
        if result:
            p[0]=_move_start(p[0],result[-1].p1)
        result.extend(p)
    if len(used)!=len(paths):
        raise ValueError("Disconnected curves: select one profile outline")
    closed=not ends
    if closed:
        result[-1]=_move_end(result[-1],result[0].p0)
    return result,closed


@dataclass(frozen=True)
class Piece:
    kind: str
    spans: tuple
    depth: float=0.
    reflect: float=1.
    error: float=0.

    @property
    def start(self): return self.spans[0].p0
    @property
    def end(self): return self.spans[-1].p1
    @property
    def chord(self): return distance(self.start,self.end)


def line_error(spans,tol):
    a,b=spans[0].p0,spans[-1].p1
    d=sub(b,a); length=norm(d)
    if length<1e-6: return None
    u=mul(d,1/length)
    limit=min(tol,length*0.0005)
    prev=0.; err=0.
    for s in spans:
        for p in (s.p0,s.h0,s.h1,s.p1):
            v=sub(p,a); x=dot(v,u)
            err=max(err,abs(cross(u,v)))
            if err>limit or x<prev-limit*0.01 or x>length+limit*0.01:
                return None
            prev=x
    return err


def arc_fit(spans,tol,poly=False):
    a,b=spans[0].p0,spans[-1].p1
    d=sub(b,a); length=norm(d)
    if length<1e-6: return None
    ux=mul(d,1/length)
    # In the chord frame a circle through both ends has center (L/2,cy).
    pts=[sample(s,j/16) for s in spans for j in range(16)]+[b]
    xy=[(dot(sub(p,a),ux),cross(ux,sub(p,a))) for p in pts]
    # Fit endpoints + all sampled positions. On polygonal sources use knots
    # to estimate center, but check the actual intervening segments too.
    fit=([xy[i*16] for i in range(len(spans))]+[xy[-1]]) if poly else xy
    den=sum(2*y*y for x,y in fit)
    if den<length*length*1e-10: return None
    cy=sum(y*(x*x+y*y-length*x) for x,y in fit)/den
    r=math.hypot(length*.5,cy)
    if not math.isfinite(r) or r<=0: return None
    radial=[(x-length*.5,y-cy) for x,y in xy]
    err=max(abs(norm(v)-r) for v in radial)
    # Relative cap prevents arbitrary small details being rounded away.
    limit=min(tol,r*0.0015,length*0.002)
    if err>limit: return None
    turns=[math.atan2(cross(v,w),dot(v,w)) for v,w in zip(radial,radial[1:])]
    sweep=sum(turns)
    if not math.radians(8)<=abs(sweep)<=math.radians(330): return None
    sign=1 if sweep>0 else -1
    if any(sign*t < -1e-8 for t in turns): return None
    if poly:
        # Don't round an intentionally angular polygon into a circle.
        if len(spans)<5: return None
        chords=[sub(s.p1,s.p0) for s in spans]
        bends=[math.atan2(cross(v,w),dot(v,w)) for v,w in zip(chords,chords[1:])]
        if any(not math.radians(.015)<=sign*t<=math.radians(15) for t in bends):
            return None
    else:
        # Circular tangent direction at the ends of each source cubic.
        for i,s in enumerate(spans):
            for tangent,v in ((sub(s.h0,s.p0),radial[i*16]),
                              (sub(s.p1,s.h1),radial[(i+1)*16])):
                t=(dot(tangent,ux),cross(ux,tangent))
                n=norm(t)
                if not n or abs(dot(t,v))/(n*r)>0.025 or sign*cross(v,t)<=0:
                    return None
    depth=2*r*math.sin(sweep/4)**2
    if depth<1e-6: return None
    bulge=-sign
    target,rr,_=circular_segments_from_chord_depth(length,depth,bulge_sign=bulge)
    center=(length*.5,bulge*(depth-rr))
    gen_err=max(abs(distance(sample(s,j/32),center)-rr) for s in target for j in range(33))
    # Both use the same analytic circle; conservative sampled error estimate.
    if err+gen_err>limit: return None
    kind="TORUS_PROFILE" if abs(sweep)>=math.radians(170) else ("OVOLO_PROFILE" if bulge>0 else "CAVETTO_PROFILE")
    reflect=-1. if kind=="TORUS_PROFILE" and bulge<0 else 1.
    return Piece(kind,tuple(spans),depth,reflect,err+gen_err)


def recognize(spans,closed,tolerance,fit_polylines=False):
    """Greedy contiguous arc/line detection; preserve unrecognised cubics."""
    if not spans or not math.isfinite(tolerance) or tolerance<=0:
        raise ValueError("Invalid curve or fit tolerance")
    if len(spans)>4096:
        raise ValueError("Too many spans: select a smaller profile")
    pieces=[]; i=0
    while i<len(spans):
        s=spans[i]
        # On exact or sampled polylines, only opt-in circular reconstruction.
        straight=line_error([s],tolerance)
        arc=None
        if straight is None:
            arc=arc_fit([s],tolerance)
            if arc:
                for j in range(i+2,min(len(spans),i+16)+1):
                    test=arc_fit(spans[i:j],tolerance)
                    if not test: break
                    arc=test
        elif fit_polylines:
            # Dense CAD tessellation can take dozens of short chords to
            # reach an identifiable sweep. Scan consistent turns first, rather
            # than giving up after just five or eight vertices.
            end=i+1
            turn=0.; orientation=0
            while end<min(len(spans),i+256):
                if line_error([spans[end]],tolerance) is None: break
                v=sub(spans[end-1].p1,spans[end-1].p0)
                w=sub(spans[end].p1,spans[end].p0)
                bend=math.atan2(cross(v,w),dot(v,w))
                direction=1 if bend>0 else -1
                if not math.radians(.015)<=abs(bend)<=math.radians(15) or (orientation and direction!=orientation):
                    break
                orientation=direction
                turn+=abs(bend)
                if turn>math.radians(329): break
                end+=1
            # Try the longest candidate first. If it is not circular, shorten
            # exponentially, then locate the longest accepted prefix.
            if end-i>=5 and turn>=math.radians(6):
                upper=end
                while end-i>=5:
                    test=arc_fit(spans[i:end],tolerance,poly=True)
                    if test:
                        arc=test; break
                    upper=end
                    end=i+(end-i)*3//4
                if arc:
                    lo=end+1; hi=upper-1
                    while lo<=hi:
                        mid=(lo+hi)//2
                        test=arc_fit(spans[i:mid],tolerance,poly=True)
                        if test: arc=test; lo=mid+1
                        else: hi=mid-1
        if arc:
            pieces.append(arc); i+=len(arc.spans); continue
        if straight is not None:
            j=i+1; err=straight
            while j<len(spans):
                candidate=line_error(spans[i:j+1],tolerance)
                if candidate is None: break
                err=candidate; j+=1
            pieces.append(Piece("LINE_PROFILE",tuple(spans[i:j]),error=err)); i=j
        else:
            if pieces and pieces[-1].kind=="CUSTOM":
                pieces[-1]=Piece("CUSTOM",pieces[-1].spans+(s,))
            else:
                pieces.append(Piece("CUSTOM",(s,)))
            i+=1
    if closed and len(pieces)==1:
        p=pieces[0]
        if p.kind!="CUSTOM" or len(p.spans)<2:
            raise ValueError("Closed curve needs at least two distinct spans")
        k=len(p.spans)//2
        pieces=[Piece("CUSTOM",p.spans[:k]),Piece("CUSTOM",p.spans[k:])]
    if len(pieces)>512:
        raise ValueError("More than 512 components: simplify the imported curve first")
    return pieces
