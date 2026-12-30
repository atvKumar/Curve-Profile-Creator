"""Read-only measurements of authored CPC and native curve centerlines.

No evaluated mesh conversion, resolution changes, generated annotations,
or geometry edits. Circle quantities are analytic CPC recipe measurements;
length and bounds are measured from the actual authored spline.
"""
from dataclasses import dataclass
from collections import OrderedDict
from fractions import Fraction
import json
import math

import bpy
from mathutils import Vector

from . import primitive_geometry

# 8-point Gauss-Legendre quadrature, adaptively subdivided at difficult
# cubic spans. Integrate the speed of the actual cubic, not sampled chords.
_NODES=(.1834346424956498,.5255324099163290,.7966664774136267,.9602898564975363)
_WEIGHTS=(.3626837833783620,.3137066458778873,.2223810344533745,.1012285362903763)
_CACHE=OrderedDict()
_CACHE_LIMIT=128


@dataclass
class Arc:
    radius: float
    sweep: float
    length: float
    chord: float
    depth: float
    center: Vector
    start: Vector
    end: Vector
    crown: Vector
    core_only: bool

    @property
    def ideal_length(self):
        return self.radius*math.radians(self.sweep)


@dataclass
class Dimensions:
    length: float
    width: float
    height: float
    thickness: float
    low: Vector
    high: Vector
    start: Vector|None
    end: Vector|None
    chord: float|None
    depth: float|None
    bearing: float|None
    tangent_angle: float|None
    arc: Arc|None


def _length(controls):
    a,b,c,d=(tuple(float(x) for x in v) for v in controls)
    u,v,w=(tuple(3*(y-x) for x,y in zip(p,q)) for p,q in ((a,b),(b,c),(c,d)))
    def speed(t):
        r=1-t
        return math.sqrt(sum((r*r*x+2*r*t*y+t*t*z)**2 for x,y,z in zip(u,v,w)))
    def integrate(lo,hi):
        mid=(lo+hi)*.5;half=(hi-lo)*.5
        return half*sum(weight*(speed(mid-half*node)+speed(mid+half*node))
                        for node,weight in zip(_NODES,_WEIGHTS))
    scale=math.dist(a,b)+math.dist(b,c)+math.dist(c,d)
    def refine(lo,hi,total,tol,depth):
        mid=(lo+hi)*.5
        left,right=integrate(lo,mid),integrate(mid,hi)
        if depth==0 or abs(left+right-total)<=tol:return left+right
        return refine(lo,mid,left,tol*.5,depth-1)+refine(mid,hi,right,tol*.5,depth-1)
    return refine(0.,1.,integrate(0.,1.),max(1e-13,scale*1e-9),10)


def _controls(obj):
    """Local authored spans and standalone points; closing segments included."""
    if not obj or obj.type!='CURVE' or obj.get("cpc_preview"):
        raise ValueError("Select a placed Bézier or Poly curve")
    if obj.mode!='OBJECT':
        raise ValueError("Measure in Object Mode")
    if obj.data.shape_keys:
        raise ValueError("Shape-key curves are not supported")
    spans=[];anchors=[];ends=None
    splines=obj.data.splines
    for s in splines:
        if s.type=='BEZIER':
            pts=list(s.bezier_points)
            anchors.extend(p.co.copy() for p in pts)
            for i in range(len(pts) if s.use_cyclic_u and len(pts)>1 else max(0,len(pts)-1)):
                a,b=pts[i],pts[(i+1)%len(pts)]
                spans.append((a.co.copy(),a.handle_right.copy(),b.handle_left.copy(),b.co.copy()))
            if len(splines)==1 and not s.use_cyclic_u and len(pts)>1:ends=(pts[0].co.copy(),pts[-1].co.copy())
        elif s.type=='POLY':
            pts=[p.co.to_3d() for p in s.points]
            anchors.extend(pts)
            for i in range(len(pts) if s.use_cyclic_u and len(pts)>1 else max(0,len(pts)-1)):
                a,b=pts[i],pts[(i+1)%len(pts)]
                spans.append((a,a+(b-a)/3,a+2*(b-a)/3,b))
            if len(splines)==1 and not s.use_cyclic_u and len(pts)>1:ends=(pts[0],pts[-1])
        else:raise ValueError("Measures Bézier and Poly splines")
    if not anchors:raise ValueError("No curve points")
    return spans,anchors,ends


def _circle_arc(obj, spans, linear, origin, lengths):
    """Only trust a circular recipe if it still matches its authored handles."""
    if not obj.get("cpc_parametric") or len(obj.data.splines)!=1 or obj.data.splines[0].type!='BEZIER':
        return None
    ident=obj.get("cpc_primitive_id")
    try:
        p=json.loads(obj.get("cpc_parameters","{}"))
        kind=p.get("path_kind") if ident=="SEMANTIC_PATH" else str(ident)+"_PROFILE"
        if kind not in {"OVOLO_PROFILE","CAVETTO_PROFILE","TORUS_PROFILE"}:return None
        # Radius has meaning after rigid/uniform planar scaling only.
        x,y=linear @ Vector((1,0,0)),linear @ Vector((0,1,0))
        factor=x.length
        if factor<1e-12 or abs(factor-y.length)>factor*1e-6 or abs(x.dot(y))>factor*y.length*1e-6:return None
        from . import architectural_recipes, semantic_paths, parametric_point_tools
        p=architectural_recipes.normalize_parameters(kind,p)
        if ident=="SEMANTIC_PATH":
            expected=semantic_paths.generate(kind,p).segments
        else:
            expected=primitive_geometry.generate(ident,width=p["width"],height=p["height"],
                shape_mode=p["shape_mode"],fullness=p["fullness"],
                arc_construction_mode=p["arc_construction_mode"],arc_depth=p["arc_depth"]).segments
        if len(expected)!=len(spans):return None
        tolerance=max(1e-9,max(p["width"],p["height"],p["arc_depth"])*1e-5)
        for actual,span in zip(spans,expected):
            for v,q in zip(actual,(span.p0,span.h0,span.h1,span.p1)):
                if (v-Vector((*q,0))).length>tolerance:return None
        center,radius,angle,sweep=parametric_point_tools._circle(kind,p)
        # A semantic wrapper rebases its core to the start of any leading
        # fillet. The analytic core center must follow the same translation.
        first=bool(ident=="SEMANTIC_PATH" and p["start_enabled"])
        last=bool(ident=="SEMANTIC_PATH" and p["end_enabled"])
        if first:center+=spans[1][0]
        world=lambda v:linear @ v+origin
        def point(t):
            a=angle+sweep*t
            return world(center+Vector((radius*math.cos(a),radius*math.sin(a),0)))
        return Arc(radius*factor,abs(math.degrees(sweep)),
            sum(lengths[int(first):len(lengths)-int(last)]),
            2*radius*factor*abs(math.sin(sweep/2)),
            2*radius*factor*math.sin(sweep/4)**2,
            world(center),point(0),point(1),point(.5),first or last)
    except (ValueError,KeyError,TypeError,IndexError,ArithmeticError):
        return None


def measure_curve(obj):
    """Measure original spline centerline in world Blender units."""
    spans,anchors,ends=_controls(obj)
    matrix=obj.matrix_world
    key=(obj.as_pointer(),tuple(tuple(row) for row in matrix),
         tuple(tuple(tuple(v) for v in span) for span in spans),
         tuple(tuple(v) for v in anchors),
         tuple(tuple(v) for v in ends) if ends else None,
         obj.get("cpc_primitive_id"),obj.get("cpc_parameters"),obj.get("cpc_parametric"))
    pointer=obj.as_pointer()
    cached=_CACHE.get(pointer)
    if cached is not None and key==cached[0]:
        _CACHE.move_to_end(pointer)
        return cached[1]
    from .size_tools import _cubic_extrema,_bounds
    origin=matrix.translation.copy()
    linear=matrix.to_3x3()
    # Keep translation separate when measuring tiny components at large offsets.
    transformed=[tuple(linear @ p for p in s) for s in spans]
    locations=[linear @ p for p in anchors]
    lengths=[]
    for s in transformed:
        lengths.append(_length(s))
        locations.extend(_cubic_extrema(*s))
    low,high=_bounds(locations)
    dims=high-low
    a=b=chord=depth=bearing=tangent_angle=None
    if ends:
        a,b=(linear @ p for p in ends)
        delta=b-a
        chord=delta.length
        flat=dims.z<=max(1e-9,max(dims.x,dims.y)*1e-6)
        if chord>1e-12 and flat:
            bearing=math.degrees(math.atan2(delta.y,delta.x))
            normal=Vector((-delta.y,delta.x,0)).normalized()
            projections=[abs((p-a).dot(normal)) for p in locations]
            for s in transformed:
                # Extrema in the chord-normal direction, not just X/Y.
                projection=[Vector(((p-a).dot(normal),0,0)) for p in s]
                projections.extend(abs(p.x) for p in _cubic_extrema(*projection))
            depth=max(projections)
        # Endpoint tangent deflection is explicitly distinct from circle sweep.
        if transformed:
            u=transformed[0][1]-transformed[0][0]
            v=transformed[-1][3]-transformed[-1][2]
            if u.length>1e-12 and v.length>1e-12:tangent_angle=math.degrees(u.angle(v))
        a+=origin;b+=origin
    arc=_circle_arc(obj,spans,linear,origin,lengths)
    result=Dimensions(sum(lengths),dims.x,dims.y,dims.z,low+origin,high+origin,
                      a,b,chord,depth,bearing,tangent_angle,arc)
    _CACHE[pointer]=(key,result)
    _CACHE.move_to_end(pointer)
    while len(_CACHE)>_CACHE_LIMIT:_CACHE.popitem(last=False)
    return result


def _fraction(inches,denominator,best_fraction):
    d=max(1,int(denominator))
    whole=int(abs(inches))
    remainder=abs(inches)-whole
    f=Fraction(remainder).limit_denominator(d) if best_fraction else Fraction(round(remainder*d),d)
    if f>=1:whole+=1;f-=1
    return whole,f


def format_value(metres,mode,denominator=16,best_fraction=False):
    """Unit display only: never round the authored component itself."""
    def decimal(value,precision,suffix):
        text=f"{value:.{precision}f}"
        if value and float(text)==0.:
            # Preserve the usual drafting precision until it would hide a
            # real, nonzero measurement; then use three significant digits.
            text=f"{value:.3g}"
        return text+suffix
    if mode=="MM":return decimal(metres*1000,2," mm")
    if mode=="CM":return decimal(metres*100,3," cm")
    if mode=="M":return decimal(metres,5," m")
    inches=metres/.0254
    if mode=="INCH":return decimal(inches,3,"″")
    if mode in {"ARCH","FRACTION"}:
        whole,f=_fraction(inches,denominator,best_fraction)
        if inches and whole==0 and not f:
            d=max(1,int(denominator))
            threshold=f"1/{d}" if d>1 else "1"
            return ("< " if inches>0 else "> -")+threshold+"″"
        sign="-" if inches<0 and (whole or f) else ""
        feet,whole=divmod(whole,12) if mode=="ARCH" else (0,whole)
        text=f"{whole} {f.numerator}/{f.denominator}" if whole and f else (
              f"{f.numerator}/{f.denominator}" if f else str(whole))
        return f"{sign}{feet}′ {text}″" if feet else f"{sign}{text}″"
    return decimal(metres*1000,2," mm") if abs(metres)<1. else decimal(metres,4," m")


def format_context(context,value):
    settings=context.scene.cpc_settings
    units=context.scene.unit_settings
    metres=value*(units.scale_length if units.system!='NONE' else 1.)
    mode=settings.measure_units
    if mode=="SCENE" and units.system!='NONE':
        try:
            text=bpy.utils.units.to_string(units.system,'LENGTH',metres,precision=5,split_unit=True)
            # Blender's native formatter can also underflow to "0 m".
            # Keep its normal unit choices, but not a false zero.
            if not metres or any(c in "123456789" for c in text):return text
        except (ValueError,TypeError):pass
        mode="INCH" if units.system=='IMPERIAL' else "MM"
    return format_value(metres,mode,settings.measure_denominator,settings.measure_fraction_mode=='BEST')


def library_size(context, dims):
    """Format cached bounds in the same physical frame used when loading."""
    addon = context.preferences.addons.get(__package__)
    prefs = getattr(addon, "preferences", None)
    mode = getattr(prefs, "library_units", "VIEWPORT")
    units = context.scene.unit_settings
    scale = units.scale_length if units.system != 'NONE' else 1.
    # Assemblies store a physical scale. Ordinary profiles load in scene units.
    source_scale = dims.get("unit") or scale
    def display(value):
        metres = value * source_scale
        if mode == 'VIEWPORT':
            return format_context(context, metres / scale)
        return format_value(metres, mode, prefs.library_denominator)
    return display(dims["width"]), display(dims["height"])


def selected_targets(context):
    if context.mode!='OBJECT':return []
    return sorted((obj for obj in context.selected_objects
                   if obj.type=='CURVE' and not obj.get("cpc_preview")),
                  key=lambda p:(int(p.get("cpc_seq",0)),p.name))


def target(context):
    parts=selected_targets(context)
    if context.object in parts:return context.object
    return parts[0] if parts else None


@dataclass
class SelectionItem:
    obj: object
    dimensions: Dimensions


@dataclass
class SelectionSummary:
    items: tuple
    total: float
    skipped: int


def selection_summary(context,parts=None):
    measured=[];skipped=0
    for obj in selected_targets(context) if parts is None else parts:
        try:measured.append(SelectionItem(obj,measure_curve(obj)))
        except ValueError:skipped+=1
    return SelectionSummary(tuple(measured),math.fsum(x.dimensions.length for x in measured),skipped)


def connected_parts(context,obj):
    """Visible topology-connected CPC parts, including hosted attachments.

    Scope to the selected part's Build/Edit session. A coincident but
    detached component does not become part of the annotation envelope.
    """
    if not obj.get("cpc_part"):return [obj]
    from . import junctions
    keys=("cpc_owner_profile_id","cpc_build_session_id")
    owner=next(((key,obj.get(key)) for key in keys if obj.get(key)),None)
    candidates=[p for p in junctions.component_objects()
                if p.type=='CURVE' and p.name in context.scene.objects
                and (owner is None or p.get(owner[0])==owner[1])]
    connected=junctions.connected_objects(obj,objects=candidates,
                 tolerance=context.scene.cpc_settings.merge_tolerance)
    visible=[p for p in connected if p==obj or p.visible_get(view_layer=context.view_layer)]
    return [obj]+sorted((p for p in visible if p!=obj),key=lambda p:(int(p.get("cpc_seq",0)),p.name))


def world_paths(obj,steps=12):
    """Lightweight visual samples of authored splines for label placement.

    These samples only locate annotation leaders and obstacles; the
    displayed length still uses accurate cubic integration.
    """
    matrix=obj.matrix_world
    paths=[]
    for spline in obj.data.splines:
        if spline.type=='POLY':
            pts=[matrix @ p.co.to_3d() for p in spline.points]
            if spline.use_cyclic_u and pts:pts.append(pts[0].copy())
            if pts:paths.append(pts)
        elif spline.type=='BEZIER':
            pts=list(spline.bezier_points)
            if not pts:continue
            path=[matrix @ pts[0].co]
            count=len(pts) if spline.use_cyclic_u and len(pts)>1 else len(pts)-1
            for i in range(count):
                a,b=pts[i],pts[(i+1)%len(pts)]
                p,q,r,z=(matrix @ v for v in (a.co,a.handle_right,b.handle_left,b.co))
                for j in range(1,steps+1):
                    t=j/steps;u=1-t
                    path.append(u**3*p+3*u*u*t*q+3*u*t*t*r+t**3*z)
            paths.append(path)
    return paths


def is_straight(d):
    return (d.arc is None and d.chord is not None and
            abs(d.length-d.chord)<=max(1e-10,d.length*1e-6))


def _span_tangent(span,end):
    a,b,c,d=span
    directions=(d-c,d-b,d-a) if end else (b-a,c-a,d-a)
    return next((v for v in directions if v.length>1e-12),None)


def _endpoint_outward(obj,end):
    try:spans,_,ends=_controls(obj)
    except ValueError:return None
    if not spans or ends is None:return None
    tangent=_span_tangent(spans[-1] if end else spans[0],end)
    if tangent is None:return None
    world=obj.matrix_world.to_3x3() @ tangent
    return world if end else -world


def _turn(u,v,axis=False):
    """Unsigned change of direction: smooth = 0°, reversal = 180°.

    At a hosted interior junction the host has two directions, so the
    unoriented tangent-line angle (0–90°) is used instead.
    """
    if u is None or v is None or u.length<1e-12 or v.length<1e-12:return None
    a,b=u.normalized(),v.normalized()
    angle=math.degrees(math.atan2(a.cross(b).length,a.dot(b)))
    return min(angle,180-angle) if axis else angle


@dataclass
class JunctionMeasure:
    label: str
    degrees: float
    point: Vector
    incoming: Vector
    outgoing: Vector
    convention: str = "TURN"


def junction_geometry(context,obj,parts=None):
    """World-space point and oriented ray pair for each measured tangent turn."""
    from . import junctions, library
    result=[]
    def add(label,point,u,v,axis=False):
        angle=_turn(u,v,axis)
        if angle is None:return
        a,b=u.normalized(),v.normalized()
        if axis and a.dot(b)<0:b=-b
        result.append(JunctionMeasure(label,angle,point.copy(),a,b))
    try:spans,_,ends=_controls(obj)
    except ValueError:return result
    # Examine adjacent spans within each spline: a corner can also exist
    # inside a single semantic component (step, groove, rebate, etc.).
    # Do not mistake the smooth subdivision of an arc for a new junction.
    p={}
    if obj.get("cpc_parametric") and obj.get("cpc_primitive_id")=="SEMANTIC_PATH":
        try:p=json.loads(obj.get("cpc_parameters","{}"))
        except (ValueError,TypeError):p={}
    matrix=obj.matrix_world.to_3x3()
    offset=0;corner=0
    for spline in obj.data.splines:
        n=len(spline.bezier_points if spline.type=='BEZIER' else spline.points)
        closed=spline.use_cyclic_u and n>1
        count=n if closed else max(0,n-1)
        for i in range(count if closed else max(0,count-1)):
            left=spans[offset+i];right=spans[offset+(i+1)%count]
            a=_span_tangent(left,1);b=_span_tangent(right,0)
            u=matrix@a if a is not None else None
            v=matrix@b if b is not None else None
            angle=_turn(u,v)
            if angle is None:continue
            labels=[]
            if ends is not None:
                if i==0 and p.get("start_enabled"):labels.append("Start fillet")
                if i==count-2 and p.get("end_enabled"):labels.append("End fillet")
            if not labels and angle>.1:
                corner+=1;labels.append(f"Corner {corner}")
            for label in labels:
                add(label,obj.matrix_world@left[3],u,v)
        offset+=count
    if ends is None:return result
    if not obj.get("cpc_part"):return result
    parts=connected_parts(context,obj) if parts is None else parts
    others=[p for p in parts if p!=obj]
    members=junctions.members_map(parts)
    tolerance=context.scene.cpc_settings.merge_tolerance
    for end in (0,1):
        prefix="End" if end else "Start"
        tangent=_endpoint_outward(obj,end)
        pos=library.object_endpoint_world(obj,end)
        ident=junctions.endpoint_id(obj,end)
        if ident:
            for other,other_end in members.get(ident,()):
                if other==obj or (pos-library.object_endpoint_world(other,other_end)).length>tolerance:continue
                v=_endpoint_outward(other,other_end)
                add(prefix+" junction",pos,tangent,-v if v is not None else None)
        hosted=junctions.hosted_attachment(obj,end)
        if hosted:
            host=next((p for p in others if p.get("cpc_component_id")==hosted["host_component_id"]),None)
            frame=junctions.host_frame_world(host,hosted) if host else None
            if frame and (pos-frame[0]).length<=tolerance:
                add(prefix+" hosted",pos,tangent,frame[1],axis=True)
    for guest,endpoint,record in junctions.hosted_children(obj,objects=parts):
        frame=junctions.host_frame_world(obj,record)
        if frame and (library.object_endpoint_world(guest,endpoint)-frame[0]).length<=tolerance:
            add("Hosted junction",frame[0],frame[1],_endpoint_outward(guest,endpoint),axis=True)
    return result


def junction_angles(context,obj,parts=None):
    """Raw tangent turns; stable measurement API independent of display."""
    return [(g.label,g.degrees) for g in junction_geometry(context,obj,parts)]


def junction_display_geometry(context,obj,parts=None):
    """Choose actual rays for the turn and/or its supplementary angle.

    For the included angle the first ray points back into the incoming
    component rather than continuing its tangent past the junction.
    Hosted junctions use the acute tangent-line turn (as before), with
    its supplementary sector supplied by the same canonical ray pair.
    """
    mode=context.scene.cpc_settings.measure_angle_mode
    result=[]
    for g in junction_geometry(context,obj,parts):
        included=180.-g.degrees
        if mode in {'INCLUDED','BOTH'}:
            result.append(JunctionMeasure(g.label,included,g.point,-g.incoming,g.outgoing,"INCLUDED"))
        # At 90 degrees both measurements have the same visible reading.
        # Prefer the actual included rays and omit the duplicated value.
        if mode=='TURN' or (mode=='BOTH' and f"{g.degrees:.2f}"!=f"{included:.2f}"):
            result.append(g)
    return result


def junction_display_label(context,g):
    """Numeric fallback is unambiguous when both sectors are requested."""
    label=g.label
    if context.scene.cpc_settings.measure_angle_mode=='BOTH':
        label+=" ("+("included" if g.convention=="INCLUDED" else "turn")+")"
    return label


def _optional_rows(context,obj,d,parts=None):
    settings=context.scene.cpc_settings
    f=lambda n:format_context(context,n)
    result=[]
    if settings.measure_show_size:
        result.append(f"W {f(d.width)}  •  H {f(d.height)}")
        if d.thickness>max(1e-9,max(d.width,d.height)*1e-6):result.append(f"Z {f(d.thickness)}")
    if settings.measure_show_junctions:
        # Preserve all distinct neighbour angles on a branched endpoint.
        groups={}
        for g in junction_display_geometry(context,obj,parts):
            groups.setdefault(junction_display_label(context,g),[]).append(g.degrees)
        for label,angles in groups.items():
            result.append(label+"  "+", ".join(f"{a:.2f}°" for a in angles))
    return result


def selection_rows(context,summary):
    f=lambda n:format_context(context,n)
    result=[f"Total length  {f(summary.total)}",
            f"{len(summary.items)} selected curves"+(f" • {summary.skipped} unsupported" if summary.skipped else "")]
    for i,item in enumerate(summary.items,1):
        obj,d=item.obj,item.dimensions
        name=obj.get("cpc_arch_component_name") or obj.get("cpc_primitive_name") or obj.name
        result.append(f"{i}. {name}  {f(d.length)}")
        result.extend("    "+row for row in _optional_rows(context,obj,d))
    return result


def annotation_rows(context,obj,d,parts=None,*,include_optional=True):
    """Primary on-curve callout, not an X/Y or chord measurement."""
    f=lambda n:format_context(context,n)
    result=["Length "+f(d.length)]
    if d.arc:
        a=d.arc
        prefix="Core " if a.core_only else ""
        result.append(f"{prefix}R {f(a.radius)}  •  {a.sweep:.2f}°")
    elif is_straight(d):
        if d.bearing is not None:result.append(f"Angle {d.bearing:.2f}°")
    elif d.tangent_angle is not None and d.tangent_angle>1e-4:
        result.append(f"End tangents {d.tangent_angle:.2f}°")
    if include_optional:result.extend(_optional_rows(context,obj,d,parts))
    if obj.modifiers:result.append("Original spline")
    return result


def rows(context,obj,d,parts=None):
    """Compact fallback readout if a clear viewport callout cannot fit."""
    f=lambda n:format_context(context,n)
    name=obj.get("cpc_arch_component_name") or obj.get("cpc_primitive_name") or obj.name
    result=[f"Dimensions • {name}",f"Spline length  {f(d.length)}"]
    if is_straight(d):
        if d.bearing is not None:result.append(f"Angle  {d.bearing:.2f}°")
    elif d.arc:
        a=d.arc;prefix="Core " if a.core_only else ""
        result.append(f"{prefix}Radius  {f(a.radius)}   Sweep  {a.sweep:.2f}°")
    elif d.tangent_angle is not None and d.tangent_angle>1e-4:
        result.append(f"Endpoint tangent angle  {d.tangent_angle:.2f}°")
    result.extend(_optional_rows(context,obj,d,parts))
    if obj.modifiers:result.append("Authored spline • modifiers ignored")
    return result


class CPC_OT_Dimensions(bpy.types.Operator):
    bl_idname="cpc.dimensions"
    bl_label="CPC: Dimensions"
    bl_description="Toggle live read-only dimensions for the active curve"
    bl_options={'REGISTER'}
    @classmethod
    def poll(cls,context):
        from . import viewport_overlay
        return context.mode=='OBJECT' and not viewport_overlay.interaction_active()
    def execute(self,context):
        settings=context.scene.cpc_settings
        settings.measure_dimensions=not settings.measure_dimensions
        return {'FINISHED'}


def _draw_menu(self,context):
    self.layout.operator(CPC_OT_Dimensions.bl_idname,icon='DRIVER_DISTANCE')


def register():
    bpy.utils.register_class(CPC_OT_Dimensions)
    bpy.types.VIEW3D_MT_object.append(_draw_menu)


def unregister():
    _CACHE.clear()
    bpy.types.VIEW3D_MT_object.remove(_draw_menu)
    bpy.utils.unregister_class(CPC_OT_Dimensions)
