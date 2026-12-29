"""Trim or split supported CPC primitives using their semantic dimensions.

New circular arcs use chord+sagitta parameters, not fitted control points.
No packed multi-part, optical or arbitrary compound geometry is silently
converted into a different shape.
"""
from dataclasses import dataclass
import json
import math

import bpy
from mathutils import Matrix, Vector

from . import (architectural_components, architectural_recipes, connected_transforms,
               junctions, library, operators, primitive_geometry, semantic_paths)

_SUPPORTED={"LINE_PROFILE","OVOLO_PROFILE","CAVETTO_PROFILE","TORUS_PROFILE","BEZIER_PROFILE"}
_LEGACY={"LINE":"LINE_PROFILE","OVOLO":"OVOLO_PROFILE",
         "CAVETTO":"CAVETTO_PROFILE","TORUS":"TORUS_PROFILE"}


@dataclass
class Piece:
    kind: str
    params: dict
    frame: Matrix


@dataclass
class Plan:
    pieces: tuple
    point: Vector
    fraction: float
    trimmed_end: int | None


def component_parameters(context,obj):
    if not obj or not obj.get("cpc_part") or not obj.get("cpc_parametric") or obj.get("cpc_preview"):
        raise ValueError("Select a placed CPC component")
    if obj not in operators._active_builder_parts(context.scene,context.scene.cpc_settings):
        raise ValueError("Select a component in the current Build/Edit session")
    if obj.parent or obj.constraints or obj.modifiers or obj.library or obj.data.library or obj.data.users>1 or obj.data.shape_keys:
        raise ValueError("Choose a plain local single-user component")
    if len(obj.data.splines)!=1 or obj.data.splines[0].type!='BEZIER' or obj.data.splines[0].use_cyclic_u:
        raise ValueError("Choose an open CPC Bézier component")
    if junctions.hosted_children(obj):
        raise ValueError("Detach hosted midpoint connections before trimming or splitting")
    if obj.get("cpc_arch_instance_id"):
        if len(architectural_components.instance_parts(obj))!=1:
            raise ValueError("Trim/Split currently supports individual CPC components, not legacy packed chains")
        kind=obj.get("cpc_arch_component_id")
        params=architectural_components.controller_parameters(obj)
    else:
        kind=_LEGACY.get(obj.get("cpc_primitive_id"))
        params=json.loads(obj.get("cpc_parameters","{}"))
    if kind not in _SUPPORTED:
        raise ValueError("Trim/Split supports Line, Ovolo, Cavetto, Torus and Bézier Profile")
    p=architectural_recipes.normalize_parameters(kind,params)
    if p["start_enabled"] or p["end_enabled"]:
        raise ValueError("Trim/Split currently requires a component without optional end extensions")
    # Refuse geometry manually changed outside CPC's dimensions.
    expected=semantic_paths.generate(kind,p).segments
    points=obj.data.splines[0].bezier_points
    if len(points)!=len(expected)+1:
        raise ValueError("Component geometry differs from its parameters")
    tolerance=max(1e-8, max(p["width"],p["height"])*1e-5)
    for i,span in enumerate(expected):
        actual=(points[i].co,points[i].handle_right,points[i+1].handle_left,points[i+1].co)
        for v,q in zip(actual,(span.p0,span.h0,span.h1,span.p1)):
            if (v-Vector((*q,0))).length>tolerance:
                raise ValueError("Component geometry differs from its parameters")
    return kind,p


def _point_on_span(obj,index,t):
    points=obj.data.splines[0].bezier_points
    if not 0<=index<len(points)-1 or not math.isfinite(t) or not 0<=t<=1:
        raise ValueError("Choose a point on the component")
    a,b=points[index],points[index+1]
    u=1-t
    return u**3*a.co+3*u*u*t*a.handle_right+3*u*t*t*b.handle_left+t**3*b.co


def _frame(start,end,reflect=1.):
    chord=end-start
    return Matrix.Translation(start) @ Matrix.Rotation(math.atan2(chord.y,chord.x),4,'Z') @ Matrix.Diagonal((1.,reflect,1.,1.))


def _line_piece(p,start,end):
    length=(end-start).length
    if length<1e-6:raise ValueError("Trim or split would make a component too short")
    return Piece("LINE_PROFILE",dict(p,width=length,height=length,start_enabled=False,end_enabled=False),_frame(start,end))


def _bezier_piece(p,points):
    """Rebase an exact de Casteljau span onto its new chord."""
    start,h0,h1,end=points
    width=(end-start).length
    if width<1e-6:raise ValueError("Trim or split would make a Bézier chord too short")
    frame=_frame(start,end)
    inverse=frame.inverted()
    a,b=inverse@h0,inverse@h1
    params=dict(p,width=width,bezier_start_x=a.x,bezier_start_y=a.y,
                bezier_end_x=b.x-width,bezier_end_y=b.y)
    return Piece("BEZIER_PROFILE",params,frame)


def _circle(kind,p):
    """Return local circle centre, radius, starting angle and signed sweep."""
    width=p["width"]
    if p["arc_construction_mode"]=="ARC_DEPTH":
        depth=p["arc_depth"]
        radius=primitive_geometry.arc_radius_from_chord_depth(width,depth)
        bulge=-1. if kind=="CAVETTO_PROFILE" else 1.
        center=Vector((width*.5,bulge*(depth-radius),0))
        start=math.atan2(-center.y,-center.x)
        sweep=-bulge*4*math.atan2(2*depth,width)
    else:
        # A canonical, unweighted circular quarter/half round can be
        # reframed as an equivalent circular Arc Depth component.
        if abs(p["fullness"]-1.)>1e-7:
            raise ValueError("Noncircular fullness curves can only split at a representable Torus crown")
        height=width*.5 if kind=="TORUS_PROFILE" and p["shape_mode"]=="CIRCLE" else p["height"]
        if kind=="TORUS_PROFILE":
            if abs(height-width*.5)>max(1e-8,width*1e-6):
                raise ValueError("Elliptical Torus can only split at its crown")
            radius=width*.5;center=Vector((radius,0,0));start=math.pi;sweep=-math.pi
        else:
            if p["shape_mode"]!="CIRCLE" and abs(height-width)>max(1e-8,width*1e-6):
                raise ValueError("Arbitrary elliptical arc trim/split is not yet representable")
            radius=width
            if kind=="OVOLO_PROFILE":center=Vector((0,radius,0));start=-math.pi/2;sweep=math.pi/2
            else:center=Vector((radius,0,0));start=math.pi;sweep=-math.pi/2
    return center,radius,start,sweep


def _arc_piece(kind,p,center,radius,start,sweep,lo,hi):
    a0=start+sweep*lo;a1=start+sweep*hi;angle=a1-a0
    point=lambda a:center+Vector((radius*math.cos(a),radius*math.sin(a),0))
    a,b=point(a0),point(a1)
    chord=(b-a).length
    depth=2*radius*math.sin(angle/4)**2
    if min(chord,depth)<1e-6:
        raise ValueError("Trim or split would make an arc too small")
    native_bulge=-1. if kind=="CAVETTO_PROFILE" else 1.
    actual_bulge=-math.copysign(1.,angle)
    params=dict(p,width=chord,height=chord,shape_mode="CIRCLE",fullness=1.,
                arc_construction_mode="ARC_DEPTH",arc_depth=depth,start_enabled=False,end_enabled=False)
    return Piece(kind,params,_frame(a,b,actual_bulge/native_bulge))


def _ellipse_crown(p):
    # A full Torus is two quarter conics. Reframe each quarter as an
    # Ovolo with swapped tangent-axis dimensions where necessary.
    rx=p["width"]*.5
    ry=rx if p["shape_mode"]=="CIRCLE" else p["height"]
    base=dict(p,shape_mode="ELLIPSE",arc_construction_mode="FULLNESS",start_enabled=False,end_enabled=False)
    left=Piece("OVOLO_PROFILE",dict(base,width=ry,height=rx),
               Matrix.Rotation(math.pi/2,4,'Z') @ Matrix.Diagonal((1.,-1.,1.,1.)))
    right=Piece("OVOLO_PROFILE",dict(base,width=rx,height=ry),
                Matrix.Translation((rx,ry,0)) @ Matrix.Diagonal((1.,-1.,1.,1.)))
    return left,right,Vector((rx,ry,0))


def plan(context,obj,index,t,action):
    if action not in {"TRIM","SPLIT"}:raise ValueError("Choose Trim or Split")
    kind,p=component_parameters(context,obj)
    picked=_point_on_span(obj,index,t)
    if kind=="LINE_PROFILE":
        a,b=Vector((0,0,0)),Vector((p["width"],0,0))
        fraction=picked.x/p["width"]
        point=Vector((p["width"]*fraction,0,0))
        if not 1e-6<fraction<1-1e-6:raise ValueError("Choose an interior point")
        if action=="TRIM":
            trim=0 if fraction<.5 else 1
            retained=_line_piece(p,point,b) if trim==0 else _line_piece(p,a,point)
            return Plan((retained,),point,fraction,trim)
        left,right=_line_piece(p,a,point),_line_piece(p,point,b)
    elif kind=="BEZIER_PROFILE":
        if index!=0 or not 1e-6<t<1-1e-6:
            raise ValueError("Choose an interior Bézier point")
        a,b=obj.data.splines[0].bezier_points
        p0,h0,h1,p1=a.co.copy(),a.handle_right.copy(),b.handle_left.copy(),b.co.copy()
        q0,q1,q2=p0.lerp(h0,t),h0.lerp(h1,t),h1.lerp(p1,t)
        r0,r1=q0.lerp(q1,t),q1.lerp(q2,t)
        point=r0.lerp(r1,t);fraction=t
        if action=="TRIM":
            # Choose the closer endpoint in the actual world-space profile.
            m=obj.matrix_world.to_3x3()
            trim=0 if (m@(point-p0)).length < (m@(point-p1)).length else 1
            points=(point,r1,q2,p1) if trim==0 else (p0,q0,r0,point)
            return Plan((_bezier_piece(p,points),),point,t,trim)
        left=_bezier_piece(p,(p0,q0,r0,point))
        right=_bezier_piece(p,(point,r1,q2,p1))
    elif kind=="TORUS_PROFILE" and p["arc_construction_mode"]=="FULLNESS" and (
            (index==0 and t>=1-1e-5) or (index==1 and t<=1e-5)):
        left,right,point=_ellipse_crown(p);fraction=.5
    else:
        center,radius,start,sweep=_circle(kind,p)
        if (picked-center).length<=1e-10:raise ValueError("Choose an interior arc point")
        angle=math.atan2(picked.y-center.y,picked.x-center.x)
        delta=((angle-start)*math.copysign(1.,sweep))%math.tau
        fraction=delta/abs(sweep)
        if not 1e-6<fraction<1-1e-6:raise ValueError("Choose an interior arc point")
        exact=start+sweep*fraction
        point=center+Vector((radius*math.cos(exact),radius*math.sin(exact),0))
        piece_kind="OVOLO_PROFILE" if action=="SPLIT" and kind=="TORUS_PROFILE" else kind
        # For trim, generate only the retained piece: a tiny discarded tip
        # must not force a failure if the retained arc is representable.
        if action=="TRIM":
            trim=0 if fraction<.5 else 1
            piece=_arc_piece(piece_kind,p,center,radius,start,sweep,fraction,1.) if trim==0 else _arc_piece(piece_kind,p,center,radius,start,sweep,0.,fraction)
            return Plan((piece,),point,fraction,trim)
        left=_arc_piece(piece_kind,p,center,radius,start,sweep,0.,fraction)
        right=_arc_piece(piece_kind,p,center,radius,start,sweep,fraction,1.)
    if action=="SPLIT":return Plan((left,right),point,fraction,None)
    trim=0 if fraction<.5 else 1
    return Plan((right if trim==0 else left,),point,fraction,trim)


def _check_trim_connection(obj,trim):
    if trim is None:return
    ident=junctions.endpoint_id(obj,trim)
    if junctions.hosted_attachment(obj,trim) or (ident and any(other!=obj for other,_ in junctions.members_map().get(ident,()))):
        raise ValueError("Detach the endpoint being trimmed first")


def _set_links(obj,end,link):
    ident,hosted=link
    junctions.set_endpoint_id(obj,end,ident)
    if hosted:junctions.set_hosted_record(obj,end,hosted)


def _place_piece(context,piece,frame,source):
    proxy,parts,_,_=architectural_components.create_preview(context,piece.kind,piece.params)
    operators._remove_part_object(proxy)
    if len(parts)!=1:
        for part in parts:operators._remove_part_object(part)
        raise ValueError("Could not create one editable CPC component")
    obj=parts[0]
    try:
        architectural_components.initialise_instance(parts,piece.kind,piece.params)
        obj.matrix_world=frame @ piece.frame
        obj["cpc_preview"]=False
        for key in ("cpc_build_session_id","cpc_owner_profile_id"):
            if source.get(key):obj[key]=source[key]
        obj["cpc_anchor_index"]=0
        obj["cpc_arch_anchor_index"]=0
        obj.show_in_front=True
        return obj
    except Exception:
        operators._remove_part_object(obj);raise


def apply_plan(context,obj,operation):
    trim=operation.trimmed_end
    _check_trim_connection(obj,trim)
    settings=context.scene.cpc_settings
    old_matrix=obj.matrix_world.copy()
    old_data=obj.data
    old_props=obj.id_properties_ensure().to_dict()
    links=[(junctions.endpoint_id(obj,end),junctions.hosted_attachment(obj,end)) for end in (0,1)]
    old_seq=int(obj.get("cpc_seq",0))
    other_sequences={p:int(p.get("cpc_seq",0)) for p in operators._active_builder_parts(context.scene,settings)
                     if p!=obj and int(p.get("cpc_seq",0))>old_seq}
    old_endpoints=[library.object_endpoint_world(obj,end).copy() for end in (0,1)]
    world_point=old_matrix @ operation.point
    staged=[]
    maintain=settings.maintain_connected_parts
    try:
        settings.maintain_connected_parts=False
        for piece in operation.pieces:
            staged.append(_place_piece(context,piece,old_matrix,obj))
        context.view_layer.update()
        tolerance=max(1e-7,(old_endpoints[1]-old_endpoints[0]).length*2e-5)
        expected=[(old_endpoints[0],world_point),(world_point,old_endpoints[1])] if trim is None else (
            [(world_point,old_endpoints[1])] if trim==0 else [(old_endpoints[0],world_point)])
        for stage,pair in zip(staged,expected):
            for end,pos in enumerate(pair):
                if (library.object_endpoint_world(stage,end)-pos).length>tolerance:
                    raise ValueError("Could not preserve the component endpoints")
        if trim is None:
            tangent=library.object_endpoint_outward_world(staged[0],1)+library.object_endpoint_outward_world(staged[1],0)
            if tangent.length>1e-4:raise ValueError("Could not retain a tangent join")
        # Keep the original object and component ID; replace only authored
        # data and CPC-owned metadata with the verified first/retained piece.
        first=staged[0]
        props=first.id_properties_ensure().to_dict()
        for key in list(obj.keys()):
            if key.startswith(("cpc_","_cpc_")):del obj[key]
        for key,value in props.items():obj[key]=value
        for key in ("cpc_component_id","cpc_arch_instance_id","cpc_build_session_id","cpc_owner_profile_id"):
            if old_props.get(key):obj[key]=old_props[key]
        obj["cpc_seq"]=old_seq
        obj.data=first.data
        obj.matrix_world=first.matrix_world.copy()
        obj["cpc_anchor_index"]=int(old_props.get("cpc_anchor_index",0))
        obj["cpc_arch_anchor_index"]=obj["cpc_anchor_index"]
        junctions.clear_object(obj)
        if trim is None:
            right=staged[1]
            for part,seq in other_sequences.items():part["cpc_seq"]=seq+1
            right["cpc_seq"]=old_seq+1
            _set_links(obj,0,links[0]);_set_links(right,1,links[1])
            junctions.connect_endpoints(obj,1,right,0,objects=(obj,right))
        else:
            _set_links(obj,1-trim,links[1-trim])
        connected_transforms.sync_objects((obj,*staged))
        context.view_layer.update()
    except Exception:
        obj.data=old_data;obj.matrix_world=old_matrix
        for key in list(obj.keys()):
            if key not in old_props:del obj[key]
        for key,value in old_props.items():obj[key]=value
        for part,seq in other_sequences.items():part["cpc_seq"]=seq
        for stage in staged:operators._remove_part_object(stage)
        connected_transforms.sync_object(obj)
        context.view_layer.update()
        raise
    else:
        # First staged data is now owned by the original component.
        operators._remove_part_object(staged[0])
        if old_data.users==0:bpy.data.curves.remove(old_data)
        for selected in list(context.selected_objects):selected.select_set(False)
        obj.select_set(True)
        if trim is None:staged[1].select_set(True)
        context.view_layer.objects.active=obj
        connected_transforms.sync_object(obj)
        context.view_layer.update()
    finally:
        settings.maintain_connected_parts=maintain
