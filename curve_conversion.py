"""Hidden native Curve → editable CPC construction command."""
import math
import uuid

import bpy
from bpy.props import BoolProperty, FloatProperty
from mathutils import Matrix, Vector

from . import (architectural_components, connected_transforms, geometry, junctions,
               library, operators, profile_recognition as recognition, viewport_overlay)


def _source(obj):
    return (obj and obj.type=='CURVE' and not any(obj.get(k) for k in
            ("cpc_part","cpc_profile","cpc_preview","cpc_arch_component")))


def _selection(context):
    return [obj for obj in context.selected_objects if _source(obj)]


def _extract(objects,tolerance):
    """Read world-space spans without altering source curves or transforms."""
    raw=[]
    for obj in objects:
        if obj.modifiers or obj.data.shape_keys:
            raise ValueError("Apply curve modifiers or shape keys on a separate copy first")
        if obj.data.bevel_depth or obj.data.bevel_object or obj.data.extrude or obj.data.taper_object:
            raise ValueError("Select plain 2D curve outlines, without bevel or extrusion")
        for sp in obj.data.splines:
            if sp.type not in {'BEZIER','POLY'}:
                raise ValueError("Convert NURBS to Bézier or Poly before conversion")
            m=obj.matrix_world
            spans=[]
            if sp.type=='BEZIER':
                pts=list(sp.bezier_points)
                for i in range(len(pts) if sp.use_cyclic_u else len(pts)-1):
                    a,b=pts[i],pts[(i+1)%len(pts)]
                    spans.append(tuple(m@v for v in (a.co,a.handle_right,b.handle_left,b.co)))
            else:
                pts=[m@p.co.xyz for p in sp.points]
                for i in range(len(pts) if sp.use_cyclic_u else len(pts)-1):
                    a,b=pts[i],pts[(i+1)%len(pts)]
                    spans.append((a,a.lerp(b,1/3),a.lerp(b,2/3),b))
            if not spans:
                raise ValueError("Every selected spline must have at least two points")
            raw.append(spans)
    if not raw:
        raise ValueError("Select a native Blender Curve")
    if sum(map(len,raw))>4096:
        raise ValueError("Too many spans: select one smaller profile")
    all_points=[p for path in raw for s in path for p in s]
    if any(not math.isfinite(v) for p in all_points for v in p):
        raise ValueError("Curve has invalid coordinates")
    origin=raw[0][0][0].copy()
    extent=max(max(p[i] for p in all_points)-min(p[i] for p in all_points) for i in (0,1))
    if extent<1e-9:
        raise ValueError("Curve has no usable XY extent")
    weld=max(1e-8,min(tolerance*.1,extent*1e-5))
    if any(abs(p.z-origin.z)>weld for p in all_points):
        raise ValueError("Curve must lie in the world XY plane; rotate a copy into XY first")
    def xy(v): return (float(v.x-origin.x),float(v.y-origin.y))
    paths=[]
    for path in raw:
        converted=[]
        for span in path:
            s=recognition.CubicSegment(*(xy(p) for p in span))
            if max(recognition.distance(s.p0,p) for p in (s.h0,s.h1,s.p1))<=1e-10:
                continue
            # A nontrivial cubic whose start/end coincide is a loop, not a line.
            # Divide exactly so closure is representable as separate components.
            if recognition.distance(s.p0,s.p1)<=1e-10:
                a,b,c=(recognition.mul(recognition.add(v,w),.5)
                    for v,w in ((s.p0,s.h0),(s.h0,s.h1),(s.h1,s.p1)))
                d=recognition.mul(recognition.add(a,b),.5)
                e=recognition.mul(recognition.add(b,c),.5)
                f=recognition.mul(recognition.add(d,e),.5)
                converted.extend((recognition.CubicSegment(s.p0,a,d,f),recognition.CubicSegment(f,e,c,s.p1)))
            else:
                converted.append(s)
        if converted: paths.append(converted)
    spans,closed=recognition.chain_paths(paths,weld)
    return origin,spans,closed,weld


def _custom(context,piece,origin):
    p0=piece.start
    def local(p): return (*recognition.sub(p,p0),0.)
    spans=piece.spans
    points=[]
    for i in range(len(spans)+1):
        p=spans[i].p0 if i<len(spans) else spans[-1].p1
        points.append(dict(co=local(p),
            handle_left=local(spans[i-1].h1 if i else p),
            handle_right=local(spans[i].h0 if i<len(spans) else p),
            handle_left_type="FREE",handle_right_type="FREE"))
    obj=geometry.create_custom_bezier_part("CPC_Converted_Bezier",{"points":points},
        library.ensure_builder_collection(context.scene))
    obj.matrix_world=Matrix.Translation(origin+Vector((*p0,0.)))
    obj["cpc_primitive_id"]=""
    obj["cpc_primitive_name"]="Custom Bézier"
    return obj


def _semantic(context,piece,origin):
    params=dict(width=piece.chord,height=piece.chord,shape_mode="CIRCLE",
                arc_construction_mode="ARC_DEPTH",arc_depth=piece.depth or .001,
                fullness=1.,start_enabled=False,end_enabled=False)
    proxy,parts,_,_=architectural_components.create_preview(context,piece.kind,params)
    operators._remove_part_object(proxy)
    if len(parts)!=1:
        raise ValueError("Unexpected multi-part component")
    obj=parts[0]
    architectural_components.initialise_instance(parts,piece.kind,params)
    x,y=recognition.sub(piece.end,piece.start)
    angle=math.atan2(y,x)
    obj.matrix_world=(Matrix.Translation(origin+Vector((*piece.start,0.))) @
                      Matrix.Rotation(angle,4,'Z') @
                      Matrix.Diagonal((1.,piece.reflect,1.,1.)))
    return obj


def convert(context,objects,tolerance,fit_polylines=True,hide_source=True):
    """Plan fully before scene writes; produce an isolated build transaction."""
    settings=context.scene.cpc_settings
    if settings.editing_profile_id or operators._active_builder_parts(context.scene,settings,True):
        raise ValueError("Commit or discard the current CPC build before converting")
    if not objects or any(not _source(obj) for obj in objects):
        raise ValueError("Select ordinary native curve objects")
    if not math.isfinite(tolerance) or tolerance<=0:
        raise ValueError("Fit tolerance must be positive")
    origin,spans,closed,weld=_extract(objects,tolerance)
    pieces=recognition.recognize(spans,closed,tolerance,fit_polylines)
    old_objects=set(bpy.data.objects); old_curves=set(bpy.data.curves)
    old_session=settings.build_session_id
    old_maintain=settings.maintain_connected_parts
    selected=list(context.selected_objects); active=context.view_layer.objects.active
    hidden={o:o.hide_get() for o in objects}
    parts=[]
    try:
        settings.maintain_connected_parts=False
        settings.build_session_id="build-"+str(uuid.uuid4())
        for i,piece in enumerate(pieces,1):
            obj=_custom(context,piece,origin) if piece.kind=="CUSTOM" else _semantic(context,piece,origin)
            parts.append(obj)
            obj["cpc_part"]=True
            obj["cpc_preview"]=False
            obj["cpc_seq"]=i
            obj["cpc_anchor_index"]=0
            obj["cpc_build_session_id"]=settings.build_session_id
            obj.show_in_front=True
            operators._ensure_component_id(obj)
        context.view_layer.update()
        # Verify actual generated world-space endpoints; no connections are
        # published if a native semantic generator disagrees with its fit.
        for obj,piece in zip(parts,pieces):
            for i,p in enumerate((piece.start,piece.end)):
                expected=origin+Vector((*p,0.))
                actual=library.object_endpoint_world(obj,i)
                if (actual-expected).length>max(weld,1e-7):
                    raise ValueError("Generated component could not preserve its endpoint")
        junctions.connect_chain(parts)
        if closed:
            junctions.connect_endpoints(parts[-1],1,parts[0],0,objects=parts)
        connected_transforms.sync_objects(parts)
        for obj in selected: obj.select_set(False)
        for obj in objects:
            if hide_source: obj.hide_set(True)
        for obj in parts: obj.select_set(True)
        context.view_layer.objects.active=parts[0]
        context.view_layer.update()
    except Exception:
        for obj in set(bpy.data.objects)-old_objects:
            operators._remove_part_object(obj)
        for data in set(bpy.data.curves)-old_curves:
            if data.users==0: bpy.data.curves.remove(data)
        settings.build_session_id=old_session
        for obj,v in hidden.items(): obj.hide_set(v)
        for obj in selected: obj.select_set(True)
        context.view_layer.objects.active=active
        raise
    finally:
        settings.maintain_connected_parts=old_maintain
    return parts,pieces,closed


class CPC_OT_ConvertCurveToProfile(bpy.types.Operator):
    bl_idname="cpc.convert_curve_to_profile"
    bl_label="CPC: Convert Curve to Profile"
    bl_description="Recognize lines and circular arcs in selected XY curves as editable CPC components; retain other shapes as custom Béziers"
    bl_options={'REGISTER','UNDO'}

    tolerance: FloatProperty(name="Fit Tolerance",description="Maximum sampled fit error in scene length units (smaller values preserve more source detail)",default=.00002,min=.0000001,soft_max=.001,precision=6,unit='LENGTH')
    fit_polylines: BoolProperty(name="Fit Sampled Arcs",description="Recognize densely sampled circular polylines when they meet the same tolerance",default=True)
    hide_source: BoolProperty(name="Hide Source",description="Hide but retain the original selected curve after conversion",default=True)

    @classmethod
    def poll(cls,context):
        return (context.mode=='OBJECT' and hasattr(context.scene,"cpc_settings")
                and not viewport_overlay.interaction_active())

    def invoke(self,context,event):
        if not _selection(context):
            self.report({'ERROR'},"Select ordinary native curve objects in Object Mode")
            return {'CANCELLED'}
        return context.window_manager.invoke_props_dialog(self,width=340)

    def execute(self,context):
        try:
            parts,pieces,closed=convert(context,_selection(context),self.tolerance,self.fit_polylines,self.hide_source)
        except Exception as exc:
            self.report({'ERROR'},str(exc))
            return {'CANCELLED'}
        custom=sum(p.kind=="CUSTOM" for p in pieces)
        lines=sum(p.kind=="LINE_PROFILE" for p in pieces)
        self.report({'INFO'},f"{len(parts)} components: {lines} lines, {len(parts)-lines-custom} arcs, {custom} custom Bézier. {'Closed' if closed else 'Open'} profile.")
        return {'FINISHED'}


def _draw_conversion_menu(self,context):
    self.layout.operator_context='INVOKE_DEFAULT'
    self.layout.operator(CPC_OT_ConvertCurveToProfile.bl_idname)


def register():
    bpy.utils.register_class(CPC_OT_ConvertCurveToProfile)
    # Blender F3 Menu Search traverses menu entries, not just RNA operators.
    bpy.types.VIEW3D_MT_object.append(_draw_conversion_menu)


def unregister():
    bpy.types.VIEW3D_MT_object.remove(_draw_conversion_menu)
    bpy.utils.unregister_class(CPC_OT_ConvertCurveToProfile)
