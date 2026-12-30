"""Editable assembly definitions. Only publish native splines at commit."""
import bpy
import json
import os
import uuid
from copy import deepcopy
from mathutils import Vector, Matrix
from .profile_presets import stable_digest
from . import library, user_profiles as lib, size_tools, properties, profile_transforms as transforms

KEY="cpc_assembly_json"

def uid():
    return uuid.uuid4().hex

def empty(context):
    return dict(unit=context.scene.unit_settings.scale_length,origin=[0.,0.],members=[],version=1)

def member(doc):
    m=dict(id=uid(),name=doc["name"],role="PROFILE",x=0.,y=0.,angle=0.,fx=1,fy=1,
           scale=1.,close="OPEN",flip=False,direction="LEFT",depth=.01)
    for k in ("geometry","recipe","placement","profile_type"):
        if k in doc:
            m[k]=deepcopy(doc[k])
    m["source"]=doc.get("id","")
    shapes(m)
    return m

def board(w,h):
    return dict(id=uid(),name="Guide board",role="BOARD",width=w,height=h,x=0.,y=0.,
                angle=0.,fx=1,fy=1,scale=1.,close="OPEN")

def frame(m):
    return (Matrix.Translation((m["x"],m["y"],0)) @ Matrix.Rotation(m["angle"],4,'Z')
            @ Matrix.Diagonal((m["fx"]*m["scale"],m["fy"]*m["scale"],1.,1.)))

def points(s):
    return s["bezier_points" if s["type"]=="BEZIER" else "points"]

def xy(p):
    return Vector(p["co"][:2])

def bounds(splines):
    pts=[]
    for s in splines:
        p=points(s)
        if s["type"]=="POLY":
            pts.extend(xy(v) for v in p)
        else:
            for a,b in zip(p,p[1:]+p[:int(s.get("cyclic",False))]):
                pts.extend(size_tools._cubic_extrema(*map(Vector,(a["co"],a["handle_right"],b["handle_left"],b["co"]))))
    return tuple(Vector((f(v.x for v in pts),f(v.y for v in pts))) for f in (min,max))

def straight(v,bez):
    if not bez:
        return dict(co=[*v,0.,1.])
    co=[*v,0.]
    return dict(co=co,handle_left=co,handle_right=co,handle_left_type="FREE",handle_right_type="FREE")

def validate_return(s,route):
    """Test straight returns against authored spans in the return's own frame."""
    p=points(s)
    eps=max(1e-10,max((q-route[0]).length for q in route)*1e-6)
    for i,(a,b) in enumerate(zip(route,route[1:])):
        axis=(b-a).normalized()
        normal=Vector((-axis.y,axis.x))
        length=(b-a).length
        for j,(v,w) in enumerate(zip(p,p[1:])):
            controls=[xy(v),xy(w)]
            if s["type"]=="BEZIER":
                controls[1:1]=[Vector(v['handle_right'][:2]),Vector(w['handle_left'][:2])]
            local=[Vector(((q-a).dot(axis),(q-a).dot(normal))) for q in controls]
            allow0=i==0 and j==len(p)-2
            allow1=i==len(route)-2 and j==0
            if allow0:local[-1]=Vector((0,0))
            if allow1:local[0]=Vector((length,0))
            if intersects(local,length,eps,allow0,allow1,0):
                raise ValueError("Return crosses profile. Flip the corner or change backing.")

def intersects(c,length,eps,start,end,depth):
    xs=[p.x for p in c];ys=[p.y for p in c]
    if min(xs)>length+eps or max(xs)<-eps or min(ys)>eps or max(ys)<-eps:
        return False
    if (min(ys)>=0 or max(ys)<=0) and max(map(abs,ys))>eps:
        if (abs(ys[0])>eps or end) and (abs(ys[-1])>eps or start):return False
    if (start and max(xs)<=eps) or (end and min(xs)>=length-eps):
        return False
    if max(map(abs,ys))<=eps:
        return True
    if depth>=28:
        return True
    left=[c[0]];right=[c[-1]]
    while len(c)>1:
        c=[(a+b)*.5 for a,b in zip(c,c[1:])]
        left.append(c[0]);right.append(c[-1])
    return (intersects(left,length,eps,start,end,depth+1) or
            intersects(right[::-1],length,eps,start,end,depth+1))

def close(s,m):
    p=points(s);a=xy(p[-1]);b=xy(p[0])
    mid=[]
    if m["close"]=="CORNER":
        mid=[Vector((a.x,b.y) if m["flip"] else (b.x,a.y))]
    elif m["close"]=="BACK":
        low,high=bounds([s])
        direction=m["direction"]
        k=0 if direction in ("LEFT","RIGHT") else 1
        pos=direction in ("RIGHT","UP")
        t=(high[k]+m["depth"] if pos else low[k]-m["depth"])
        mid=[a.copy(),b.copy()]
        for q in mid:q[k]=t
        if (mid[0]-mid[1]).length<1e-9:
            raise ValueError("Returns overlap. Choose another direction.")
    elif m["close"]!="DIRECT":
        raise ValueError("Unknown closure")
    route=[a]+[q for q in mid if min((q-a).length,(q-b).length)>1e-9]+[b]
    bez=s["type"]=="BEZIER"
    if (a-b).length<1e-9 or (not bez and len(p)+len(route)-2<3):
        raise ValueError("Cannot close this outline")
    validate_return(s,route)
    if bez:
        p[-1]["handle_right"]=list(p[-1]["co"])
        p[0]["handle_left"]=list(p[0]["co"])
    p.extend(straight(q,bez) for q in route[1:-1])
    s["cyclic"]=True

def shapes(m,origin=(0,0),local=False):
    if m["role"]=="BOARD":
        w,h=m["width"],m["height"]
        if min(w,h)<=0:raise ValueError("Invalid board size")
        spl=[dict(type="POLY",cyclic=True,points=[straight(v,False) for v in ((0,0),(w,0),(w,h),(0,h))])]
    elif m["role"]=="PROFILE":
        spl=deepcopy(m["geometry"]["splines"])
    else:
        raise ValueError("Unknown member role")
    if not spl or any(s['type'] not in ('BEZIER','POLY') or len(points(s))<2 for s in spl):
        raise ValueError("Use a planar Bézier or Poly profile")
    mat=Matrix.Translation((-origin[0],-origin[1],0)) @ frame(m)
    for s in spl:
        s.setdefault("cyclic",False)
        for p in points(s):
            if s["type"]=="BEZIER":
                for key in ("handle_left","handle_right"):
                    p.setdefault(key,p["co"])
                    p[key+"_type"]="FREE"
            if any(abs(p[k][2])>1e-6 for k in ("co","handle_left","handle_right") if k in p):
                raise ValueError("Profile must lie in XY")
    if m["close"]!="OPEN":
        if len(spl)!=1 or spl[0]["cyclic"]:raise ValueError("Select one open outline")
        close(spl[0],m)
    if not local:
        for s in spl:
            for p in points(s):
                for key in ("co","handle_left","handle_right"):
                    if key in p:
                        v=mat @ Vector(p[key][:3])
                        p[key]=[v.x,v.y,0.] + ([1.] if s["type"]=="POLY" else [])
    return spl

def output(d):
    if len({m['id'] for m in d['members']})!=len(d['members']):
        raise ValueError("Duplicate assembly member identity")
    if d['version']!=1 or d['unit']<=0:raise ValueError("Unsupported assembly format")
    spl=[];owners=[];res=12
    for m in d["members"]:
        curves=shapes(m,d["origin"])
        if m["role"]=="BOARD":continue
        res=max(res,m['geometry'].get('resolution_u',12))
        for i,s in enumerate(curves):
            spl.append(s)
            owners.append([m["id"],i])
    if not spl:raise ValueError("Add a decorative profile before committing")
    return dict(dimensions="2D",resolution_u=res,render_resolution_u=max(res,24),splines=spl),owners

def read(obj):
    return json.loads(obj[KEY])

def convert_units(d,context):
    unit=context.scene.unit_settings.scale_length
    f=d['unit']/unit
    d["unit"]=unit
    d["origin"]=[v*f for v in d["origin"]]
    for m in d["members"]:
        for k in ("x","y","scale"):m[k]*=f
    return d

def commit(context,d,name,target=None):
    raw=json.dumps(d,allow_nan=False)
    snapshot,owners=output(d)
    if target is not None and (target.library or target.data.library or not target.get(KEY)):
        raise ValueError("Choose a local assembly")
    obj=lib._new_curve_from_geometry(snapshot,name,library.ensure_profile_collection(context.scene))
    obj.data.fill_mode='NONE'
    if target is not None:
        obj.data.resolution_u=target.data.resolution_u
        obj.data.render_resolution_u=target.data.render_resolution_u
        if transforms.has_profile_placement_state(target):
            obj.data.transform(transforms.build_profile_placement_matrix(transforms.profile_placement_state(target)))
        old=target.data
        target.data=obj.data
        bpy.data.objects.remove(obj,do_unlink=True)
        if not old.users:bpy.data.curves.remove(old)
        obj=target
    else:
        obj["cpc_profile_id"]="assembly-"+uid()
    context.view_layer.update()
    obj[KEY]=raw
    obj["cpc_spline_owners"]=json.dumps(owners)
    if context.mode=='OBJECT' and obj.name in context.view_layer.objects:
        for v in list(context.selected_objects):v.select_set(False)
        obj.select_set(True)
        context.view_layer.objects.active=obj
    settings=context.scene.cpc_settings
    if target is None:settings.fill_caps=False
    settings.active_profile=obj
    properties.capture_profile_adjust_baseline(obj)
    return obj

def validate(doc):
    if doc.get("format")!="CPC_ASSEMBLY" or doc.get("format_version")!=1 or doc.get("profile_type")!="ASSEMBLY":
        raise ValueError("Unsupported assembly preset")
    d=doc["assembly"]
    if not doc.get("id") or not doc.get("name") or d.get("version")!=1 or not d.get("members"):
        raise ValueError("Incomplete assembly preset")
    json.dumps(d,allow_nan=False)
    doc.pop("preview",None)
    return doc

def load(context,doc):
    d=convert_units(deepcopy(doc["assembly"]),context)
    for m in d["members"]:m["id"]=uid()
    obj=commit(context,d,doc["name"])
    obj["cpc_assembly_preset"]=doc["id"]
    obj["cpc_assembly_digest"]=stable_digest(doc)
    return obj

def save(settings,obj,name,category,tags,replace=False):
    if not name.strip():raise ValueError("Enter an assembly name")
    d=read(obj)
    geometry,_=output(d)
    directory=lib.library_dir(settings)
    os.makedirs(directory,exist_ok=True)
    ident=uid()
    path=os.path.join(directory,ident+".cpcassembly")
    if replace:
        src=lib._source_preset(settings,obj.get("cpc_assembly_preset"))
        if not src or src[1].get('profile_type')!='ASSEMBLY':
            raise ValueError("Original assembly missing or ambiguous. Save as new.")
        path,previous=src
        if obj.get("cpc_assembly_digest")!=stable_digest(previous):
            raise ValueError("Library copy changed. Reload it or save as new.")
        ident=previous["id"]
    cat,tags=lib._category_and_tags(category,tags)
    doc=dict(format="CPC_ASSEMBLY",format_version=1,id=ident,name=name.strip(),profile_type="ASSEMBLY",
             classification=dict(category=cat,tags=tags),assembly=d)
    if replace:
        for k in ('description','source'):
            if k in previous:doc[k]=previous[k]
    lib._atomic_write_json(path,doc)
    obj["cpc_assembly_preset"]=ident
    obj["cpc_assembly_digest"]=stable_digest(doc)
    try:lib.generate_thumbnail(geometry,path+".png")
    except Exception:pass
    lib.refresh_library(settings)
    return os.path.basename(path)
