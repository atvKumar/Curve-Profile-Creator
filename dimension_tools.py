"""Read-only measurements of authored CPC and native curve centerlines.

No evaluated mesh conversion, resolution changes, generated annotations,
or geometry edits. Circle quantities are analytic CPC recipe measurements;
length and bounds are measured from the actual authored spline.
"""
from dataclasses import dataclass
from fractions import Fraction
import json
import math

import bpy
from mathutils import Vector

from . import interaction_units, primitive_geometry

# 8-point Gauss-Legendre quadrature, adaptively subdivided at difficult
# cubic spans. Integrate the speed of the actual cubic, not sampled chords.
_NODES=(.1834346424956498,.5255324099163290,.7966664774136267,.9602898564975363)
_WEIGHTS=(.3626837833783620,.3137066458778873,.2223810344533745,.1012285362903763)
_CACHE=None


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
    global _CACHE
    spans,anchors,ends=_controls(obj)
    matrix=obj.matrix_world
    key=(obj.as_pointer(),tuple(tuple(row) for row in matrix),
         tuple(tuple(tuple(v) for v in span) for span in spans),
         tuple(tuple(v) for v in anchors),
         tuple(tuple(v) for v in ends) if ends else None,
         obj.get("cpc_primitive_id"),obj.get("cpc_parameters"),obj.get("cpc_parametric"))
    if _CACHE is not None and key==_CACHE[0]:return _CACHE[1]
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
    _CACHE=(key,result)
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
    if mode=="MM":return f"{metres*1000:.2f} mm"
    if mode=="CM":return f"{metres*100:.3f} cm"
    if mode=="M":return f"{metres:.5f} m"
    inches=metres/.0254
    if mode=="INCH":return f"{inches:.3f}″"
    if mode in {"ARCH","FRACTION"}:
        whole,f=_fraction(inches,denominator,best_fraction)
        sign="-" if inches<0 and (whole or f) else ""
        feet,whole=divmod(whole,12) if mode=="ARCH" else (0,whole)
        text=f"{whole} {f.numerator}/{f.denominator}" if whole and f else (
              f"{f.numerator}/{f.denominator}" if f else str(whole))
        return f"{sign}{feet}′ {text}″" if feet else f"{sign}{text}″"
    return interaction_units.format_metric(metres)


def format_context(context,value):
    settings=context.scene.cpc_settings
    units=context.scene.unit_settings
    metres=value*(units.scale_length if units.system!='NONE' else 1.)
    mode=settings.measure_units
    if mode=="SCENE" and units.system!='NONE':
        try:return bpy.utils.units.to_string(units.system,'LENGTH',metres,precision=5,split_unit=True)
        except (ValueError,TypeError):pass
    return format_value(metres,mode,settings.measure_denominator,settings.measure_fraction_mode=='BEST')


def target(context):
    obj=context.object
    if (context.mode=='OBJECT' and obj and obj.type=='CURVE' and obj.select_get()
            and not obj.get("cpc_preview")):
        return obj
    return None


def rows(context,obj,d):
    f=lambda n:format_context(context,n)
    name=obj.get("cpc_arch_component_name") or obj.get("cpc_primitive_name") or obj.name
    result=[f"Dimensions • {name}",f"Spline length  {f(d.length)}",
            f"X  {f(d.width)}   Y  {f(d.height)}"]
    if d.thickness>max(1e-9,max(d.width,d.height)*1e-6):
        result.append(f"Z  {f(d.thickness)}")
    if d.arc:
        a=d.arc;prefix="Core " if a.core_only else ""
        if a.core_only:result.append(f"Core spline length  {f(a.length)}")
        result.append(f"{prefix}Circular length  {f(a.ideal_length)}")
        result.extend([f"{prefix}Chord  {f(a.chord)}   Depth  {f(a.depth)}",
                       f"{prefix}Radius  {f(a.radius)}   Sweep  {a.sweep:.2f}°"])
    elif d.chord is not None:
        result.append(f"Chord  {f(d.chord)}")
        if d.depth is not None and d.depth>1e-9:result.append(f"Depth  {f(d.depth)}")
        if d.tangent_angle is not None and d.tangent_angle>1e-4:result.append(f"Endpoint tangent angle  {d.tangent_angle:.2f}°")
    if d.bearing is not None:result.append(f"Chord angle  {d.bearing:.2f}°")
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
    global _CACHE
    _CACHE=None
    bpy.types.VIEW3D_MT_object.remove(_draw_menu)
    bpy.utils.unregister_class(CPC_OT_Dimensions)
