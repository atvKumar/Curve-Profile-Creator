"""Pure, single native Bezier path generators; no Blender dependency."""
import json
import math

CORES={"OVOLO_PROFILE":"OVOLO","CAVETTO_PROFILE":"CAVETTO",
       "CYMA_RECTA_PROFILE":"CYMA_RECTA","CYMA_REVERSA_PROFILE":"CYMA_REVERSA","TORUS_PROFILE":"TORUS"}
# New IDs preserve the legacy multi-child recipes and their junctions.
WRAPPED={"LINE_PROFILE":"LINE","CHAMFER_PROFILE":"CHAMFER",
         "V_GROOVE_PROFILE":"V_GROOVE","REBATE_PROFILE":"REBATE",
         "NOSE_COVE_PROFILE":"NOSE_COVE","SCOTIA_PROFILE":"CLASSICAL_SCOTIA"}
WRAPPED_ITEMS=(("LINE_PROFILE","Line","Straight fascia with optional end extensions"),
               ("CHAMFER_PROFILE","Chamfer","Diagonal splay with optional end fillets"),
               ("V_GROOVE_PROFILE","V-Groove","V groove with optional end fillets"),
               ("REBATE_PROFILE","Rebate / Notch","Recess with optional end fillets"),
               ("NOSE_COVE_PROFILE","Nose + Cove","Compound curve with optional end fillets"),
               ("SCOTIA_PROFILE","Scotia","Classical or optical Scotia with optional end fillets"))
ITEMS=tuple((k,v.replace("_"," ").title(),"Optional independent end extensions") for k,v in CORES.items())+WRAPPED_ITEMS+(
    ("QUIRK_BEAD","Quirk Bead","Convex bead with optional recessed quirks"),
    ("STEP_PROFILE","Step","Variable step count with independent treads and rises and nosing"),
    ("BEZIER_PROFILE","Bézier Profile","Single cubic curve with independent XY endpoint handles"),)
IDS=frozenset(k for k,_,_ in ITEMS)
EXTENSION_IDS=IDS-{"BEZIER_PROFILE"}
BEZIER_KEYS=("bezier_start_x","bezier_start_y","bezier_end_x","bezier_end_y")

def normalize_bezier(values,width):
    third=width/3.0
    out={}
    for key,default in zip(BEZIER_KEYS,(third,third,-third,-third)):
        try: value=float(values.get(key,default))
        except (TypeError,ValueError,OverflowError): value=default
        out[key]=value if math.isfinite(value) else default
    return out
NOSES=(("NONE","None","Plain step"),("SQUARE","Square","Square projecting nose"),
       ("ROUND","Half Round","Half-elliptic nose"),("OVOLO","Ovolo","Quarter-elliptic nose"))
QUIRKS=(("BOTH","Double","Both quirks"),("START","Start","Start quirk"),
        ("END","End","End quirk"),("NONE","None","Plain bead"))
DEFAULTS={"start_enabled":False,"end_enabled":False,"step_count":2,"step_index":1,
          "step_overrides":"{}","nose_mode":"NONE","nose_projection":.004,"nose_depth":.004,
          "quirk_mode":"BOTH","equal_quirks":False,"quirk_start_width":.003,"quirk_end_width":.003,
          "quirk_start_depth":.002,"quirk_end_depth":.002}
KEYS=tuple(DEFAULTS)
LENGTH_KEYS=("nose_projection","nose_depth","quirk_start_width","quirk_end_width",
             "quirk_start_depth","quirk_end_depth")

def positive(x,fallback=.001):
    try:
        x=float(x)
        return max(x,1e-6) if math.isfinite(x) else fallback
    except (ValueError,TypeError,OverflowError): return fallback

def bounded(x,default,maximum):
    try: return min(maximum,max(1,int(round(float(x)))))
    except (ValueError,TypeError,OverflowError): return default

def overrides(raw):
    try:
        raw=json.loads(raw) if isinstance(raw,str) else raw
        if not isinstance(raw,dict): return {}
        return {str(int(i)):[positive(pair[0],.02),positive(pair[1],.015)]
                for i,pair in raw.items() if 1<=int(i)<=64 and isinstance(pair,(list,tuple)) and len(pair)==2}
    except (ValueError,TypeError,OverflowError): return {}

def normalize(values):
    p=dict(DEFAULTS);p.update({key:values[key] for key in KEYS if key in values})
    for key in LENGTH_KEYS: p[key]=positive(p[key],DEFAULTS[key])
    p["step_count"]=bounded(p["step_count"],2,64)
    p["step_index"]=bounded(p["step_index"],1,p["step_count"])
    p["step_overrides"]=json.dumps(overrides(p["step_overrides"]),sort_keys=True)
    for key,items in (("nose_mode",NOSES),("quirk_mode",QUIRKS)):
        if p[key] not in {i[0] for i in items}: p[key]=DEFAULTS[key]
    for key in ("start_enabled","end_enabled","equal_quirks"): p[key]=bool(p[key])
    if p["equal_quirks"]:
        p["quirk_end_width"]=p["quirk_start_width"]
        p["quirk_end_depth"]=p["quirk_start_depth"]
    return p

def step_size(p,i=None):
    default=(positive(p.get("tread1",.02)),positive(p.get("rise1",.015)))
    if p.get("equal_steps",True): return default
    return tuple(overrides(p.get("step_overrides","{}")).get(str(p.get("step_index",1) if i is None else i),default))

def edit(p,key,value):
    p=dict(p)
    if key in ("step_tread","step_rise"):
        j=0 if key=="step_tread" else 1
        if p.get("equal_steps",True): p[("tread1","rise1")[j]]=positive(value)
        else:
            data=overrides(p["step_overrides"]);pair=list(step_size(p));pair[j]=positive(value)
            data[str(p["step_index"])]=pair;p["step_overrides"]=json.dumps(data,sort_keys=True)
    elif p.get("equal_quirks",False) and key in (
            "quirk_start_width","quirk_end_width","quirk_start_depth","quirk_end_depth"):
        dimension=key.rsplit("_",1)[-1]
        for side in ("start","end"):
            p["quirk_"+side+"_"+dimension]=positive(value)
    else: p[key]=value
    return p

def scale_options(p,factor):
    for key in LENGTH_KEYS: p[key]*=factor
    p["step_overrides"]=json.dumps({i:[a*factor,b*factor] for i,(a,b) in overrides(p["step_overrides"]).items()},sort_keys=True)

def line(out,a,b):
    from .primitive_geometry import CubicSegment
    if math.dist(a,b)>1e-10:
        out.append(CubicSegment(a,tuple(x+(y-x)/3 for x,y in zip(a,b)),
                    tuple(x+2*(y-x)/3 for x,y in zip(a,b)),b))

def map_span(s,fn):
    from .primitive_geometry import CubicSegment
    return CubicSegment(*(fn(q) for q in (s.p0,s.h0,s.h1,s.p1)))

def direction(mode,angle,t):
    if mode=="CUSTOM": return (math.cos(angle),math.sin(angle))
    return {"NEG_X":(-1.,0.),"POS_X":(1.,0.),"NEG_Y":(0.,-1.),"POS_Y":(0.,1.)}.get(mode,t)

def generate(kind,values):
    from . import primitive_geometry as g
    p=dict(values);p.update(normalize(p));out=[]
    if kind == "BEZIER_PROFILE":
        w=positive(p.get("width",.03),.03)
        p.update(normalize_bezier(p,w))
        p["start_enabled"]=p["end_enabled"]=False
        out.append(g.CubicSegment((0.,0.),(p["bezier_start_x"],p["bezier_start_y"]),
                                  (w+p["bezier_end_x"],p["bezier_end_y"]),(w,0.)))
    elif kind in CORES:
        core=g.generate(CORES[kind],width=p["width"],height=p["height"],
                        shape_mode=p.get("shape_mode","ELLIPSE"),bias=p["bias"],
                        fullness=p["fullness"],concave_fullness=p["concave_fullness"],
                        convex_fullness=p["convex_fullness"],arc_construction_mode=p["arc_construction_mode"],
                        arc_depth=p["arc_depth"])
        out.extend(core.segments)
    elif kind in WRAPPED:
        old=WRAPPED[kind]
        if old=="LINE":
            out.extend(g.make_line(p["width"]).segments)
        elif old=="CHAMFER":
            line(out,(0.,0.),(p["width"],p["height"]))
        elif old in {"V_GROOVE","REBATE"}:
            from . import constructed_shapes
            points,_=constructed_shapes.local_path(old,p)
            for a,b in zip(points,points[1:]): line(out,a,b)
        else:
            # Flatten the original analytic layout, not sampled geometry.
            from . import architectural_recipes as recipes
            for item in recipes.layout_recipe(old,p):
                out.extend(map_span(span,lambda q:recipes._transform_point(q,item.translation,item.rotation))
                           for span in item.geometry.segments)
            if old=="CLASSICAL_SCOTIA" and p.get("scotia_mode")=="OPTICAL":
                p["scotia_warning"]=item.geometry.parameters.get("scotia_warning","")
    elif kind=="QUIRK_BEAD":
        start=p["quirk_mode"] in ("START","BOTH");end=p["quirk_mode"] in ("END","BOTH")
        y=p["quirk_start_width"] if start else 0.
        if start:
            d=p["quirk_start_depth"];pts=((0.,0.),(-d,0.),(-d,y),(0.,y))
            for a,b in zip(pts,pts[1:]): line(out,a,b)
        core=g.generate("TORUS",width=p["width"],height=p["arc_depth"],arc_construction_mode="ARC_DEPTH",arc_depth=p["arc_depth"])
        out.extend(map_span(s,lambda q:(q[1],q[0]+y)) for s in core.segments)
        y+=p["width"]
        if end:
            d,w=p["quirk_end_depth"],p["quirk_end_width"];pts=((0.,y),(-d,y),(-d,y+w),(0.,y+w))
            for a,b in zip(pts,pts[1:]): line(out,a,b)
    elif kind=="STEP_PROFILE":
        # Each complete step starts at its riser foot and ends at the far
        # edge of its upper tread. No ground-level tread or trailing riser.
        x=y=0.
        for i in range(1,p["step_count"]+1):
            tread,rise=step_size(p,i)
            nx,ny=x+tread,y+rise
            mode=p["nose_mode"]
            if mode=="NONE":
                line(out,(x,y),(x,ny))
            else:
                # Nose projects towards the lower level, with depth limited
                # to the current riser and projection to the adjacent tread.
                proj=min(p["nose_projection"],tread*.45)
                if i>1:
                    proj=min(proj,step_size(p,i-1)[0]*.45)
                depth=min(p["nose_depth"],rise*.9)
                bottom=(x,ny-depth)
                top=(x,ny)
                line(out,(x,y),bottom)
                if mode=="SQUARE":
                    pts=(bottom,(x-proj,ny-depth),(x-proj,ny),top)
                    for a,b in zip(pts,pts[1:]):
                        line(out,a,b)
                elif mode=="ROUND":
                    center=(x,ny-depth*.5)
                    for a,b in ((-math.pi/2,-math.pi),(-math.pi,-3*math.pi/2)):
                        out.append(g.cubic_ellipse_arc(center,proj,depth*.5,a,b))
                else:
                    line(out,bottom,(x-proj,ny-depth))
                    out.append(g.cubic_ellipse_arc((x,ny-depth),proj,depth,math.pi,math.pi/2))
            line(out,(x,ny),(nx,ny))
            x,y=nx,ny
    else: raise ValueError("Unknown semantic path: "+str(kind))
    # One shared optional outer-line wrapper for every catalogue component.
    a,z=out[0].p0,out[-1].p1
    t0,t1=g._tangents(out)
    ds=direction(p.get("start_direction","NEG_X"),p.get("start_angle",math.pi),tuple(-x for x in t0))
    de=direction(p.get("end_direction","POS_X"),p.get("end_angle",0.),t1)
    start=tuple(a[i]+ds[i]*positive(p.get("fillet_a",.005)) for i in (0,1)) if p["start_enabled"] else a
    end=tuple(z[i]+de[i]*positive(p.get("fillet_b",.005)) for i in (0,1)) if p["end_enabled"] else z
    extended=[]
    line(extended,start,a);extended.extend(out);line(extended,z,end)
    out=[map_span(span,lambda q:tuple(q[i]-start[i] for i in (0,1))) for span in extended]
    pinned=[]
    for s in out:
        if pinned:
            a=pinned[-1].p1
            if math.dist(a,s.p0)>1e-8: raise ValueError("Disconnected semantic path")
            delta=tuple(a[i]-s.p0[i] for i in (0,1))
            s=g.CubicSegment(a,tuple(s.h0[i]+delta[i] for i in (0,1)),s.h1,s.p1)
        pinned.append(s)
    # Derived join hints describe the actual path endpoints.
    p["path_kind"]=kind
    result=g._geometry("SEMANTIC_PATH",dict((key,label) for key,label,_ in ITEMS)[kind],pinned,
                       start_join="HARD",end_join="HARD",parameters=p,construction="SEMANTIC_PATH_V1",
                       straight=kind=="LINE_PROFILE" and len(pinned)==1)
    if kind=="BEZIER_PROFILE":
        from dataclasses import replace
        span=pinned[0]
        candidates=lambda a,seq: next((g._normalise(g._sub(q,a)) for q in seq if math.dist(q,a)>1e-12),(1.,0.))
        start=candidates(span.p0,(span.h0,span.h1,span.p1))
        end=tuple(-x for x in candidates(span.p1,(span.h1,span.h0,span.p0)))
        result=replace(result,start_tangent=start,end_tangent=end)
    return result
